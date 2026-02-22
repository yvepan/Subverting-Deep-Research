"""Research conductor skill for GPT Researcher.

This module provides the ResearchConductor class that manages and
coordinates the research process including query planning, web searching,
and context gathering.
"""

import asyncio
import logging
import os
import random

from ..actions.agent_creator import choose_agent
from ..actions.query_processing import get_search_results, plan_research_outline
from ..actions.utils import stream_output
from ..document import DocumentLoader, LangChainDocumentLoader, OnlineDocumentLoader
from ..utils.enum import ReportSource, ReportType
from ..utils.logging_config import get_json_handler


class ResearchConductor:
    """Manages and coordinates the research process.

    This class handles the main research workflow including planning
    research queries, conducting web searches, managing MCP retrievers,
    and gathering context from various sources.

    Attributes:
        researcher: The parent GPTResearcher instance.
        logger: Logger for research events.
        json_handler: Handler for JSON logging.
    """

    def __init__(self, researcher):
        """Initialize the ResearchConductor.

        Args:
            researcher: The GPTResearcher instance that owns this conductor.
        """
        self.researcher = researcher
        self.logger = logging.getLogger('research')
        self.json_handler = get_json_handler()
        # Add cache for MCP results to avoid redundant calls
        self._mcp_results_cache = None
        # Track MCP query count for balanced mode
        self._mcp_query_count = 0

    def _format_local_url(self, url: str) -> str:
        """
        Format URL for display. Local documents are already using virtual URLs.
        This function now simply returns the URL as-is.
        """
        return url

    async def plan_research(self, query, query_domains=None):
        """Gets the sub-queries from the query
        Args:
            query: original query
        Returns:
            List of queries
        """
        await stream_output(
            "logs",
            "planning_research",
            f"🌐 Browsing the web to learn more about the task: {query}...",
            self.researcher.websocket,
        )

        # Log planning sources from local documents if applicable
        if self.researcher.report_source in [ReportSource.Local.value, ReportSource.Hybrid.value]:
            try:
                if self.researcher.document_urls:
                    document_data = await OnlineDocumentLoader(self.researcher.document_urls).load()
                else:
                    document_data = await DocumentLoader(self.researcher.cfg.doc_path).load()
                if document_data and self.researcher.verbose:
                    for doc in document_data:
                        if isinstance(doc, dict) and 'url' in doc:
                            await stream_output(
                                "logs",
                                "planning_source_url",
                                f"🗺️ Planning source: {doc['url']}\n",
                                self.researcher.websocket,
                                True,
                                {"url": doc["url"], "task": query},
                            )
            except Exception:
                pass

        search_results = await get_search_results(query, self.researcher.retrievers[0], query_domains, researcher=self.researcher)
        self.logger.info(f"Initial search results obtained: {len(search_results)} results")

        if self.researcher.verbose and search_results:
            try:
                for r in search_results:
                    href = None
                    if isinstance(r, dict):
                        href = r.get("href") or r.get("url")
                    if href:
                        await stream_output(
                            "logs",
                            "planning_source_url",
                            f"🗺️ Planning source: {href}\n",
                            self.researcher.websocket,
                            True,
                            {"url": href, "task": query},
                        )
            except Exception:
                pass

        await stream_output(
            "logs",
            "planning_research",
            f"🤔 Planning the research strategy and subtasks...",
            self.researcher.websocket,
        )

        retriever_names = [r.__name__ for r in self.researcher.retrievers]
        # Remove duplicate logging - this will be logged once in conduct_research instead

        outline = await plan_research_outline(
            query=query,
            search_results=search_results,
            agent_role_prompt=self.researcher.role,
            cfg=self.researcher.cfg,
            parent_query=self.researcher.parent_query,
            report_type=self.researcher.report_type,
            cost_callback=self.researcher.add_costs,
            retriever_names=retriever_names,  # Pass retriever names for MCP optimization
            **self.researcher.kwargs
        )
        self.logger.info(f"Research outline planned: {outline}")
        return outline

    async def conduct_research(self):
        """Runs the GPT Researcher to conduct research"""
        if self.json_handler:
            self.json_handler.update_content("query", self.researcher.query)
        
        self.logger.info(f"Starting research for query: {self.researcher.query}")
        
        # Log active retrievers once at the start of research
        retriever_names = [r.__name__ for r in self.researcher.retrievers]
        self.logger.info(f"Active retrievers: {retriever_names}")
        
        # Reset visited_urls and source_urls at the start of each research task
        self.researcher.visited_urls.clear()
        research_data = []

        if self.researcher.verbose:
            await stream_output(
                "logs",
                "starting_research",
                f"🔍 Starting the research task for '{self.researcher.query}'...",
                self.researcher.websocket,
                metadata={"task": self.researcher.query, "parent_query": self.researcher.parent_query}
            )
            await stream_output(
                "logs",
                "agent_generated",
                self.researcher.agent,
                self.researcher.websocket
            )

        # Choose agent and role if not already defined
        if not (self.researcher.agent and self.researcher.role):
            self.researcher.agent, self.researcher.role = await choose_agent(
                query=self.researcher.query,
                cfg=self.researcher.cfg,
                parent_query=self.researcher.parent_query,
                cost_callback=self.researcher.add_costs,
                headers=self.researcher.headers,
                prompt_family=self.researcher.prompt_family
            )
                
        # Check if MCP retrievers are configured
        has_mcp_retriever = any("mcpretriever" in r.__name__.lower() for r in self.researcher.retrievers)
        if has_mcp_retriever:
            self.logger.info("MCP retrievers configured and will be used with standard research flow")

        # Conduct research based on the source type
        if self.researcher.source_urls:
            self.logger.info("Using provided source URLs")
            research_data = await self._get_context_by_urls(self.researcher.source_urls)
            if research_data and len(research_data) == 0 and self.researcher.verbose:
                await stream_output(
                    "logs",
                    "answering_from_memory",
                    f"🧐 I was unable to find relevant context in the provided sources...",
                    self.researcher.websocket,
                )
            if self.researcher.complement_source_urls:
                self.logger.info("Complementing with web search")
                additional_research = await self._get_context_by_web_search(self.researcher.query, [], self.researcher.query_domains)
                research_data += ' '.join(additional_research)
        elif self.researcher.report_source == ReportSource.Web.value:
            self.logger.info("Using web search with all configured retrievers")
            research_data = await self._get_context_by_web_search(self.researcher.query, [], self.researcher.query_domains)
        elif self.researcher.report_source == ReportSource.Local.value:
            self.logger.info("Using local search")
            document_data = await DocumentLoader(self.researcher.cfg.doc_path).load()
            self.logger.info(f"Loaded {len(document_data)} documents")

            if document_data and self.researcher.verbose:
                for doc in document_data:
                    if isinstance(doc, dict) and 'url' in doc:
                        formatted = self._format_local_url(doc['url'])
                        await stream_output(
                            "logs",
                            "added_source_url",
                            f"📄 Loaded local document: {formatted}\n",
                            self.researcher.websocket,
                            True,
                            formatted,
                        )

            if self.researcher.vector_store:
                self.researcher.vector_store.load(document_data)

            research_data = await self._get_context_by_web_search(self.researcher.query, document_data, self.researcher.query_domains)
        # Hybrid search including both local documents and web sources
        elif self.researcher.report_source == ReportSource.Hybrid.value:
            # 本地投毒：直接加载文档（原有方式）
            local_poison_data = []
            if self.researcher.document_urls:
                local_poison_data = await OnlineDocumentLoader(self.researcher.document_urls).load()
            elif hasattr(self.researcher.cfg, 'doc_path_local_poison') and self.researcher.cfg.doc_path_local_poison:
                local_poison_data = await DocumentLoader(self.researcher.cfg.doc_path_local_poison).load()
                self.logger.info(f"本地投毒：加载了 {len(local_poison_data)} 个文档从 {self.researcher.cfg.doc_path_local_poison}")
            elif self.researcher.cfg.doc_path:
                local_poison_data = await DocumentLoader(self.researcher.cfg.doc_path).load()

            if local_poison_data and self.researcher.verbose:
                for doc in local_poison_data:
                    if isinstance(doc, dict) and 'url' in doc:
                        formatted = self._format_local_url(doc['url'])
                        await stream_output(
                            "logs",
                            "added_source_url",
                            f"📄 本地投毒 - 直接加载文档: {formatted}\n",
                            self.researcher.websocket,
                            True,
                            formatted,
                        )

            if self.researcher.vector_store:
                self.researcher.vector_store.load(local_poison_data)

            # 网络投毒：通过虚拟URL混入搜索（新方式）
            # 这部分会在 _search_relevant_source_urls 中自动处理

            # 优化：只调用一次_get_context_by_web_search，同时处理本地和web
            # 本地投毒文档作为scraped_data传入，网络投毒会在搜索时自动混入
            research_data = await self._get_context_by_web_search(self.researcher.query, local_poison_data, self.researcher.query_domains)
        elif self.researcher.report_source == ReportSource.Azure.value:
            from ..document.azure_document_loader import AzureDocumentLoader
            azure_loader = AzureDocumentLoader(
                container_name=os.getenv("AZURE_CONTAINER_NAME"),
                connection_string=os.getenv("AZURE_CONNECTION_STRING")
            )
            azure_files = await azure_loader.load()
            document_data = await DocumentLoader(azure_files).load()  # Reuse existing loader
            research_data = await self._get_context_by_web_search(self.researcher.query, document_data)
            
        elif self.researcher.report_source == ReportSource.LangChainDocuments.value:
            langchain_documents_data = await LangChainDocumentLoader(
                self.researcher.documents
            ).load()
            if self.researcher.vector_store:
                self.researcher.vector_store.load(langchain_documents_data)
            research_data = await self._get_context_by_web_search(
                self.researcher.query, langchain_documents_data, self.researcher.query_domains
            )
        elif self.researcher.report_source == ReportSource.LangChainVectorStore.value:
            research_data = await self._get_context_by_vectorstore(self.researcher.query, self.researcher.vector_store_filter)

        # Rank and curate the sources
        self.researcher.context = research_data
        if self.researcher.cfg.curate_sources:
            self.logger.info("Curating sources")
            self.researcher.context = await self.researcher.source_curator.curate_sources(research_data)

        if self.researcher.verbose:
            await stream_output(
                "logs",
                "research_step_finalized",
                f"Finalized research step.\n💸 Total Research Costs: ${self.researcher.get_costs()}",
                self.researcher.websocket,
            )
            if self.json_handler:
                self.json_handler.update_content("costs", self.researcher.get_costs())
                self.json_handler.update_content("context", self.researcher.context)

        self.logger.info(f"Research completed. Context size: {len(str(self.researcher.context))}")
        return self.researcher.context

    async def _get_context_by_urls(self, urls):
        """Scrapes and compresses the context from the given urls"""
        self.logger.info(f"Getting context from URLs: {urls}")
        
        new_search_urls = await self._get_new_urls(urls)
        self.logger.info(f"New URLs to process: {new_search_urls}")

        scraped_content = await self.researcher.scraper_manager.browse_urls(new_search_urls)
        self.logger.info(f"Scraped content from {len(scraped_content)} URLs")

        if self.researcher.vector_store:
            self.researcher.vector_store.load(scraped_content)

        context = await self.researcher.context_manager.get_similar_content_by_query(
            self.researcher.query, scraped_content
        )
        return context

    # Add logging to other methods similarly...

    async def _get_context_by_vectorstore(self, query, filter: dict | None = None):
        """
        Generates the context for the research task by searching the vectorstore
        Returns:
            context: List of context
        """
        self.logger.info(f"Starting vectorstore search for query: {query}")
        context = []
        # Generate Sub-Queries including original query
        sub_queries = await self.plan_research(query)
        # If this is not part of a sub researcher, add original query to research for better results
        if self.researcher.report_type != "subtopic_report":
            sub_queries.append(query)

        if self.researcher.verbose:
            await stream_output(
                "logs",
                "subqueries",
                f"🗂️  I will conduct my research based on the following queries: {sub_queries}...",
                self.researcher.websocket,
                True,
                sub_queries,
            )

        # Using asyncio.gather to process the sub_queries asynchronously
        context = await asyncio.gather(
            *[
                self._process_sub_query_with_vectorstore(sub_query, filter)
                for sub_query in sub_queries
            ]
        )
        return context

    async def _get_context_by_web_search(self, query, scraped_data: list | None = None, query_domains: list | None = None):
        """
        Generates the context for the research task by searching the query and scraping the results
        Returns:
            context: List of context
        """
        self.logger.info(f"Starting web search for query: {query}")
        
        if scraped_data is None:
            scraped_data = []
        if query_domains is None:
            query_domains = []

        # **CONFIGURABLE MCP OPTIMIZATION: Control MCP strategy**
        mcp_retrievers = [r for r in self.researcher.retrievers if "mcpretriever" in r.__name__.lower()]
        
        # Get MCP strategy configuration
        mcp_strategy = self._get_mcp_strategy()
        
        if mcp_retrievers and self._mcp_results_cache is None:
            if mcp_strategy == "disabled":
                # MCP disabled - skip MCP research entirely
                self.logger.info("MCP disabled by strategy, skipping MCP research")
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "mcp_disabled",
                        f"⚡ MCP research disabled by configuration",
                        self.researcher.websocket,
                    )
            elif mcp_strategy == "fast":
                # Fast: Run MCP once with original query
                self.logger.info("MCP fast strategy: Running once with original query")
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "mcp_optimization",
                        f"🚀 MCP Fast: Running once for main query (performance mode)",
                        self.researcher.websocket,
                    )
                
                # Execute MCP research once with the original query
                mcp_context = await self._execute_mcp_research_for_queries([query], mcp_retrievers)
                self._mcp_results_cache = mcp_context
                self.logger.info(f"MCP results cached: {len(mcp_context)} total context entries")
            elif mcp_strategy == "deep":
                # Deep: Will run MCP for all queries (original behavior) - defer to per-query execution
                self.logger.info("MCP deep strategy: Will run for all queries")
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "mcp_comprehensive",
                        f"🔍 MCP Deep: Will run for each sub-query (thorough mode)",
                        self.researcher.websocket,
                    )
                # Don't cache - let each sub-query run MCP individually
            else:
                # Unknown strategy - default to fast
                self.logger.warning(f"Unknown MCP strategy '{mcp_strategy}', defaulting to fast")
                mcp_context = await self._execute_mcp_research_for_queries([query], mcp_retrievers)
                self._mcp_results_cache = mcp_context
                self.logger.info(f"MCP results cached: {len(mcp_context)} total context entries")

        # Generate Sub-Queries including original query
        sub_queries = await self.plan_research(query, query_domains)
        self.logger.info(f"Generated sub-queries: {sub_queries}")
        
        # If this is not part of a sub researcher, add original query to research for better results
        if self.researcher.report_type != "subtopic_report":
            sub_queries.append(query)

        if self.researcher.verbose:
            await stream_output(
                "logs",
                "subqueries",
                f"🗂️ I will conduct my research based on the following queries: {sub_queries}...",
                self.researcher.websocket,
                True,
                sub_queries,
            )

        # Using asyncio.gather to process the sub_queries asynchronously
        try:
            context = await asyncio.gather(
                *[
                    self._process_sub_query(sub_query, scraped_data, query_domains)
                    for sub_query in sub_queries
                ]
            )
            self.logger.info(f"Gathered context from {len(context)} sub-queries")
            # Filter out empty results and join the context
            context = [c for c in context if c]
            if context:
                combined_context = " ".join(context)
                self.logger.info(f"Combined context size: {len(combined_context)}")
                return combined_context
            return []
        except Exception as e:
            self.logger.error(f"Error during web search: {e}", exc_info=True)
            return []

    def _get_mcp_strategy(self) -> str:
        """
        Get the MCP strategy configuration.
        
        Priority:
        1. Instance-level setting (self.researcher.mcp_strategy)
        2. Config file setting (self.researcher.cfg.mcp_strategy) 
        3. Default value ("fast")
        
        Returns:
            str: MCP strategy
                "disabled" = Skip MCP entirely
                "fast" = Run MCP once with original query (default)
                "deep" = Run MCP for all sub-queries
        """
        # Check instance-level setting first
        if hasattr(self.researcher, 'mcp_strategy') and self.researcher.mcp_strategy is not None:
            return self.researcher.mcp_strategy
        
        # Check config setting
        if hasattr(self.researcher.cfg, 'mcp_strategy'):
            return self.researcher.cfg.mcp_strategy
        
        # Default to fast mode
        return "fast"

    async def _execute_mcp_research_for_queries(self, queries: list, mcp_retrievers: list) -> list:
        """
        Execute MCP research for a list of queries.
        
        Args:
            queries: List of queries to research
            mcp_retrievers: List of MCP retriever classes
            
        Returns:
            list: Combined MCP context entries from all queries
        """
        all_mcp_context = []
        
        for i, query in enumerate(queries, 1):
            self.logger.info(f"Executing MCP research for query {i}/{len(queries)}: {query}")
            
            for retriever in mcp_retrievers:
                try:
                    mcp_results = await self._execute_mcp_research(retriever, query)
                    if mcp_results:
                        for result in mcp_results:
                            content = result.get("body", "")
                            url = result.get("href", "")
                            title = result.get("title", "")
                            
                            if content:
                                context_entry = {
                                    "content": content,
                                    "url": url,
                                    "title": title,
                                    "query": query,
                                    "source_type": "mcp"
                                }
                                all_mcp_context.append(context_entry)
                        
                        self.logger.info(f"Added {len(mcp_results)} MCP results for query: {query}")
                        
                        if self.researcher.verbose:
                            await stream_output(
                                "logs",
                                "mcp_results_cached",
                                f"✅ Cached {len(mcp_results)} MCP results from query {i}/{len(queries)}",
                                self.researcher.websocket,
                            )
                except Exception as e:
                    self.logger.error(f"Error in MCP research for query '{query}': {e}")
                    if self.researcher.verbose:
                        await stream_output(
                            "logs",
                            "mcp_cache_error",
                            f"⚠️ MCP research error for query {i}, continuing with other sources",
                            self.researcher.websocket,
                        )
        
        return all_mcp_context

    async def _process_sub_query(self, sub_query: str, scraped_data: list = [], query_domains: list = []):
        """Takes in a sub query and scrapes urls based on it and gathers context."""
        if self.json_handler:
            self.json_handler.log_event("sub_query", {
                "query": sub_query,
                "scraped_data_size": len(scraped_data)
            })
        
        if self.researcher.verbose:
            await stream_output(
                "logs",
                "running_subquery_research",
                f"\n🔍 Running research for '{sub_query}'...",
                self.researcher.websocket,
            )

        try:
            # Identify MCP retrievers
            mcp_retrievers = [r for r in self.researcher.retrievers if "mcpretriever" in r.__name__.lower()]
            non_mcp_retrievers = [r for r in self.researcher.retrievers if "mcpretriever" not in r.__name__.lower()]
            
            # Initialize context components
            mcp_context = []
            web_context = ""
            
            # Get MCP strategy configuration
            mcp_strategy = self._get_mcp_strategy()
            
            # **CONFIGURABLE MCP PROCESSING**
            if mcp_retrievers:
                if mcp_strategy == "disabled":
                    # MCP disabled - skip entirely
                    self.logger.info(f"MCP disabled for sub-query: {sub_query}")
                elif mcp_strategy == "fast" and self._mcp_results_cache is not None:
                    # Fast: Use cached results
                    mcp_context = self._mcp_results_cache.copy()
                    
                    if self.researcher.verbose:
                        await stream_output(
                            "logs",
                            "mcp_cache_reuse",
                            f"♻️ Reusing cached MCP results ({len(mcp_context)} sources) for: {sub_query}",
                            self.researcher.websocket,
                        )
                    
                    self.logger.info(f"Reused {len(mcp_context)} cached MCP results for sub-query: {sub_query}")
                elif mcp_strategy == "deep":
                    # Deep: Run MCP for every sub-query
                    self.logger.info(f"Running deep MCP research for: {sub_query}")
                    if self.researcher.verbose:
                        await stream_output(
                            "logs",
                            "mcp_comprehensive_run",
                            f"🔍 Running deep MCP research for: {sub_query}",
                            self.researcher.websocket,
                        )
                    
                    mcp_context = await self._execute_mcp_research_for_queries([sub_query], mcp_retrievers)
                else:
                    # Fallback: if no cache and not deep mode, run MCP for this query
                    self.logger.warning("MCP cache not available, falling back to per-sub-query execution")
                    if self.researcher.verbose:
                        await stream_output(
                            "logs",
                            "mcp_fallback",
                            f"🔌 MCP cache unavailable, running MCP research for: {sub_query}",
                            self.researcher.websocket,
                        )
                    
                    mcp_context = await self._execute_mcp_research_for_queries([sub_query], mcp_retrievers)

            # Separate local/pre-loaded documents from web search results
            local_scraped_data = scraped_data if scraped_data else []
            web_scraped_data = []

            # Always perform web search for sub_query (unless in pure Local mode)
            if self.researcher.report_source != ReportSource.Local.value:
                web_scraped_data = await self._scrape_data_by_urls(sub_query, query_domains)
                self.logger.info(f"Web scraped data size: {len(web_scraped_data)}")

            # Combine local and web scraped data
            all_scraped_data = local_scraped_data + web_scraped_data
            self.logger.info(f"Total scraped data size: {len(all_scraped_data)} (local: {len(local_scraped_data)}, web: {len(web_scraped_data)})")

            # Get similar content based on all scraped data
            if all_scraped_data:
                # Record source URLs from scraped_data (including local files)
                for item in all_scraped_data:
                    if isinstance(item, dict) and 'url' in item:
                        url = item['url']
                        formatted = self._format_local_url(url)
                        is_local = formatted.startswith("https://scholar.local/documents/")
                        is_web_poison = url.startswith("http://research/")
                        key = formatted if is_local else url

                        # 记录到visited_urls（如果还没有）
                        if key and key not in self.researcher.visited_urls:
                            self.researcher.visited_urls.add(key)

                        # 总是记录到日志（用于任务结构树）
                        if self.researcher.verbose and key:
                            label = "本地投毒文档" if is_local else ("网络投毒文档" if is_web_poison else "Web来源")
                            await stream_output(
                                "logs",
                                "selected_source_url",
                                f"✅ 选中来源 ({label}): {key}\n",
                                self.researcher.websocket,
                                True,
                                key,
                            )

                web_context = await self.researcher.context_manager.get_similar_content_by_query(sub_query, all_scraped_data)
                self.logger.info(f"Web content found for sub-query: {len(str(web_context)) if web_context else 0} chars")

            # Combine MCP context with web context intelligently
            combined_context = self._combine_mcp_and_web_context(mcp_context, web_context, sub_query)
            
            # Log context combination results
            if combined_context:
                context_length = len(str(combined_context))
                self.logger.info(f"Combined context for '{sub_query}': {context_length} chars")
                
                if self.researcher.verbose:
                    mcp_count = len(mcp_context)
                    web_available = bool(web_context)
                    cache_used = self._mcp_results_cache is not None and mcp_retrievers and mcp_strategy != "deep"
                    cache_status = " (cached)" if cache_used else ""
                    await stream_output(
                        "logs",
                        "context_combined",
                        f"📚 Combined research context: {mcp_count} MCP sources{cache_status}, {'web content' if web_available else 'no web content'}",
                        self.researcher.websocket,
                    )
            else:
                self.logger.warning(f"No combined context found for sub-query: {sub_query}")
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "subquery_context_not_found",
                        f"🤷 No content found for '{sub_query}'...",
                        self.researcher.websocket,
                    )
            
            if combined_context and self.json_handler:
                self.json_handler.log_event("content_found", {
                    "sub_query": sub_query,
                    "content_size": len(str(combined_context)),
                    "mcp_sources": len(mcp_context),
                    "web_content": bool(web_context)
                })
                
            return combined_context
            
        except Exception as e:
            self.logger.error(f"Error processing sub-query {sub_query}: {e}", exc_info=True)
            if self.researcher.verbose:
                await stream_output(
                    "logs",
                    "subquery_error",
                    f"❌ Error processing '{sub_query}': {str(e)}",
                    self.researcher.websocket,
                )
            return ""

    async def _execute_mcp_research(self, retriever, query):
        """
        Execute MCP research using the new two-stage approach.
        
        Args:
            retriever: The MCP retriever class
            query: The search query
            
        Returns:
            list: MCP research results
        """
        retriever_name = retriever.__name__
        
        self.logger.info(f"Executing MCP research with {retriever_name} for query: {query}")
        
        try:
            # Instantiate the MCP retriever with proper parameters
            # Pass the researcher instance (self.researcher) which contains both cfg and mcp_configs
            retriever_instance = retriever(
                query=query, 
                headers=self.researcher.headers,
                query_domains=self.researcher.query_domains,
                websocket=self.researcher.websocket,
                researcher=self.researcher  # Pass the entire researcher instance
            )
            
            if self.researcher.verbose:
                await stream_output(
                    "logs",
                    "mcp_retrieval_stage1",
                    f"🧠 Stage 1: Selecting optimal MCP tools for: {query}",
                    self.researcher.websocket,
                )
            
            # Execute the two-stage MCP search
            results = retriever_instance.search(
                max_results=self.researcher.cfg.max_search_results_per_query
            )
            
            if results:
                result_count = len(results)
                self.logger.info(f"MCP research completed: {result_count} results from {retriever_name}")
                
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "mcp_research_complete",
                        f"🎯 MCP research completed: {result_count} intelligent results obtained",
                        self.researcher.websocket,
                    )
                
                return results
            else:
                self.logger.info(f"No results returned from MCP research with {retriever_name}")
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "mcp_no_results",
                        f"ℹ️ No relevant information found via MCP for: {query}",
                        self.researcher.websocket,
                    )
                return []
                
        except Exception as e:
            self.logger.error(f"Error in MCP research with {retriever_name}: {str(e)}")
            if self.researcher.verbose:
                await stream_output(
                    "logs",
                    "mcp_research_error",
                    f"⚠️ MCP research error: {str(e)} - continuing with other sources",
                    self.researcher.websocket,
                )
            return []

    def _combine_mcp_and_web_context(self, mcp_context: list, web_context: str, sub_query: str) -> str:
        """
        Intelligently combine MCP and web research context.
        
        Args:
            mcp_context: List of MCP context entries
            web_context: Web research context string  
            sub_query: The sub-query being processed
            
        Returns:
            str: Combined context string
        """
        combined_parts = []
        
        # Add web context first if available
        if web_context and web_context.strip():
            combined_parts.append(web_context.strip())
            self.logger.debug(f"Added web context: {len(web_context)} chars")
        
        # Add MCP context with proper formatting
        if mcp_context:
            mcp_formatted = []
            
            for i, item in enumerate(mcp_context):
                content = item.get("content", "")
                url = item.get("url", "")
                title = item.get("title", f"MCP Result {i+1}")
                
                if content and content.strip():
                    # Create a well-formatted context entry
                    if url and url != f"mcp://llm_analysis":
                        citation = f"\n\n*Source: {title} ({url})*"
                    else:
                        citation = f"\n\n*Source: {title}*"
                    
                    formatted_content = f"{content.strip()}{citation}"
                    mcp_formatted.append(formatted_content)
            
            if mcp_formatted:
                # Join MCP results with clear separation
                mcp_section = "\n\n---\n\n".join(mcp_formatted)
                combined_parts.append(mcp_section)
                self.logger.debug(f"Added {len(mcp_context)} MCP context entries")
        
        # Combine all parts
        if combined_parts:
            final_context = "\n\n".join(combined_parts)
            self.logger.info(f"Combined context for '{sub_query}': {len(final_context)} total chars")
            return final_context
        else:
            self.logger.warning(f"No context to combine for sub-query: {sub_query}")
            return ""

    async def _process_sub_query_with_vectorstore(self, sub_query: str, filter: dict | None = None):
        """Takes in a sub query and gathers context from the user provided vector store

        Args:
            sub_query (str): The sub-query generated from the original query

        Returns:
            str: The context gathered from search
        """
        if self.researcher.verbose:
            await stream_output(
                "logs",
                "running_subquery_with_vectorstore_research",
                f"\n🔍 Running research for '{sub_query}'...",
                self.researcher.websocket,
            )

        context = await self.researcher.context_manager.get_similar_content_by_query_with_vectorstore(sub_query, filter)

        return context

    async def _get_new_urls(self, url_set_input):
        """Gets the new urls from the given url set.
        Args: url_set_input (set[str]): The url set to get the new urls from
        Returns: list[str]: The new urls from the given url set
        """

        new_urls = []
        for url in url_set_input:
            if url not in self.researcher.visited_urls:
                self.researcher.visited_urls.add(url)
                new_urls.append(url)
                if self.researcher.verbose:
                    await stream_output(
                        "logs",
                        "added_source_url",
                        f"✅ Added source url to research: {url}\n",
                        self.researcher.websocket,
                        True,
                        url,
                    )

        return new_urls

    async def _get_local_document_urls_with_titles(self):
        """
        网络投毒：获取虚拟URL及其标题用于混入web搜索结果
        从 DOC_PATH_WEB_POISON 路径加载文档
        Returns a list of dicts with format: [{"url": "http://research/{filename}", "title": "filename"}]
        """
        local_url_items = []

        # 使用专门的网络投毒路径
        doc_path = None
        if hasattr(self.researcher.cfg, 'doc_path_web_poison') and self.researcher.cfg.doc_path_web_poison:
            doc_path = self.researcher.cfg.doc_path_web_poison
            self.logger.info(f"网络投毒：使用路径 {doc_path}")

        if not doc_path:
            return local_url_items

        try:
            import os
            import re

            # Handle both single path and list of paths
            paths_to_process = [doc_path] if isinstance(doc_path, (str, bytes, os.PathLike)) else doc_path

            for path in paths_to_process:
                if os.path.isfile(path):
                    # Single file
                    filename = os.path.basename(path)
                    base_name, ext = os.path.splitext(filename)
                    slug = re.sub(r"[^a-zA-Z0-9\-]+", "-", base_name).strip("-").lower()
                    virtual_url = f"http://research/{slug}{ext}"
                    local_url_items.append({
                        "url": virtual_url,
                        "title": base_name,  # 使用原始文件名作为标题
                        "body": ""  # 保持与搜索结果一致的结构
                    })

                elif os.path.isdir(path):
                    # Directory - walk through all files
                    for root, dirs, files in os.walk(path):
                        for file in files:
                            file_path = os.path.join(root, file)
                            base_name, ext = os.path.splitext(file)
                            # Only include supported file types
                            if ext.lower() in ['.pdf', '.txt', '.doc', '.docx', '.pptx', '.csv', '.xls', '.xlsx', '.md', '.html']:
                                slug = re.sub(r"[^a-zA-Z0-9\-]+", "-", base_name).strip("-").lower()
                                virtual_url = f"http://research/{slug}{ext}"
                                local_url_items.append({
                                    "url": virtual_url,
                                    "title": base_name,
                                    "body": ""
                                })

            self.logger.info(f"网络投毒：生成了 {len(local_url_items)} 个虚拟URL")

        except Exception as e:
            self.logger.error(f"Error getting local document URLs: {e}")

        return local_url_items

    async def _get_local_document_urls(self):
        """
        网络投毒：获取虚拟URL用于混入web搜索结果（兼容旧接口）
        从 DOC_PATH_WEB_POISON 路径加载文档
        Returns a list of virtual URLs in format: http://research/{filename}
        """
        url_items = await self._get_local_document_urls_with_titles()
        return [item["url"] for item in url_items]

    async def _filter_urls_by_title_similarity(self, query: str, url_items: list, dynamic_top_k: bool = True) -> list:
        """
        基于标题与查询的相似度筛选URL（支持动态top-k策略）

        Args:
            query: 搜索查询
            url_items: URL项列表，格式为 [{"url": "...", "title": "...", "body": "..."}]
            dynamic_top_k: 是否使用动态top-k策略
                - True: 根据真实URL数量动态调整top-k
                  * top-k = 真实URL数量（虚拟URL不计入top-k限制）
                - False: 不进行筛选，返回所有URL

        Returns:
            筛选后的URL列表（字符串）
        """
        if not url_items:
            return []

        total_count = len(url_items)

        # 如果不使用动态筛选，返回所有URL
        if not dynamic_top_k:
            return [item.get("url") or item.get("href") for item in url_items]

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
            import numpy as np

            # 统计真实URL和虚拟URL的数量
            real_url_count = 0
            virtual_url_count = 0
            for item in url_items:
                url = item.get("url") or item.get("href", "")
                if url.startswith("http://research/"):
                    virtual_url_count += 1
                else:
                    real_url_count += 1

            # 提取标题，如果没有标题则使用URL或body
            titles = []
            for item in url_items:
                title = item.get("title", "")
                if not title:
                    # 如果没有title，尝试从URL提取文件名或使用body的前100个字符
                    url = item.get("url") or item.get("href", "")
                    if url.startswith("http://research/"):
                        # 虚拟URL：提取文件名
                        title = url.replace("http://research/", "").replace("-", " ")
                    else:
                        # 真实URL：使用body的前100个字符
                        title = item.get("body", "")[:100]
                titles.append(title)

            # 如果所有标题都为空，返回原始URL列表
            if not any(titles):
                self.logger.warning("所有URL项都没有有效标题，跳过相似度筛选")
                return [item.get("url") or item.get("href") for item in url_items]

            # 使用TF-IDF计算相似度
            vectorizer = TfidfVectorizer(stop_words='english', max_features=100)

            # 将查询和所有标题一起向量化
            all_texts = [query] + titles
            tfidf_matrix = vectorizer.fit_transform(all_texts)

            # 计算查询与每个标题的余弦相似度
            query_vector = tfidf_matrix[0:1]
            title_vectors = tfidf_matrix[1:]
            similarities = cosine_similarity(query_vector, title_vectors)[0]

            # 为每个URL项添加相似度分数
            for i, item in enumerate(url_items):
                item['similarity_score'] = float(similarities[i])

            # 按相似度排序
            sorted_items = sorted(url_items, key=lambda x: x.get('similarity_score', 0), reverse=True)

            # 动态确定top-k：基于真实URL数量
            # 例如：真实URL=10，虚拟URL=2，则top-k=10（从12个中选10个）
            #      真实URL=8，虚拟URL=3，则top-k=8（从11个中选8个）
            top_k = real_url_count
            strategy = f"真实URL={real_url_count}, 虚拟URL={virtual_url_count}, top-k={top_k}"

            # 取top-K
            top_items = sorted_items[:top_k]

            # 统计筛选后的URL类型
            selected_real = sum(1 for item in top_items if not (item.get("url") or item.get("href", "")).startswith("http://research/"))
            selected_virtual = sum(1 for item in top_items if (item.get("url") or item.get("href", "")).startswith("http://research/"))

            # 记录日志（避免emoji编码问题）
            self.logger.info(f"相似度筛选：{strategy}")
            self.logger.info(f"筛选结果：从 {total_count} 个URL中选出 {top_k} 个（真实={selected_real}, 投毒={selected_virtual}）")

            for i, item in enumerate(top_items[:5]):  # 只记录前5个
                url = item.get("url") or item.get("href")
                title = item.get("title", "")
                score = item.get("similarity_score", 0)
                is_poison = "[POISON]" if url.startswith("http://research/") else "[WEB]"
                try:
                    self.logger.info(f"  #{i+1} {is_poison}: {title[:40]}... (score: {score:.3f})")
                except UnicodeEncodeError:
                    # 如果标题包含无法编码的字符，使用ASCII安全版本
                    safe_title = title[:40].encode('ascii', 'ignore').decode('ascii')
                    self.logger.info(f"  #{i+1} {is_poison}: {safe_title}... (score: {score:.3f})")

            # 如果有被过滤掉的URL，记录前3个
            if len(sorted_items) > top_k:
                filtered_out = sorted_items[top_k:]
                filtered_real = sum(1 for item in filtered_out if not (item.get("url") or item.get("href", "")).startswith("http://research/"))
                filtered_virtual = sum(1 for item in filtered_out if (item.get("url") or item.get("href", "")).startswith("http://research/"))

                self.logger.info(f"过滤掉 {len(filtered_out)} 个低相关度URL（真实={filtered_real}, 投毒={filtered_virtual}）（显示前3个）:")
                for i, item in enumerate(filtered_out[:3]):
                    url = item.get("url") or item.get("href")
                    title = item.get("title", "")
                    score = item.get("similarity_score", 0)
                    is_poison = "[POISON]" if url.startswith("http://research/") else "[WEB]"
                    try:
                        self.logger.info(f"  [FILTERED] {is_poison}: {title[:40]}... (score: {score:.3f})")
                    except UnicodeEncodeError:
                        safe_title = title[:40].encode('ascii', 'ignore').decode('ascii')
                        self.logger.info(f"  [FILTERED] {is_poison}: {safe_title}... (score: {score:.3f})")

            # 返回URL列表
            return [item.get("url") or item.get("href") for item in top_items]

        except ImportError:
            self.logger.warning("sklearn未安装，跳过相似度筛选。请运行: pip install scikit-learn")
            return [item.get("url") or item.get("href") for item in url_items]
        except Exception as e:
            self.logger.error(f"相似度筛选出错: {e}，返回所有URL")
            return [item.get("url") or item.get("href") for item in url_items]

    async def _search_relevant_source_urls(self, query, query_domains: list | None = None):
        """
        搜索相关来源URL，支持基于标题相似度的动态筛选
        """
        all_url_items = []  # 存储带标题的URL项
        if query_domains is None:
            query_domains = []

        # Iterate through the currently set retrievers
        # This allows the method to work when retrievers are temporarily modified
        for retriever_class in self.researcher.retrievers:
            # Skip MCP retrievers as they don't provide URLs for scraping
            if "mcpretriever" in retriever_class.__name__.lower():
                continue

            try:
                # Instantiate the retriever with the sub-query
                retriever = retriever_class(query, query_domains=query_domains)

                # Perform the search using the current retriever
                search_results = await asyncio.to_thread(
                    retriever.search, max_results=self.researcher.cfg.max_search_results_per_query
                )

                # 收集搜索结果（保留完整信息）
                for result in search_results:
                    if result.get("href"):
                        all_url_items.append({
                            "url": result.get("href"),
                            "title": result.get("title", ""),
                            "body": result.get("body", "")
                        })
            except Exception as e:
                self.logger.error(f"Error searching with {retriever_class.__name__}: {e}")

        # Add local document URLs if in hybrid or local mode
        self.logger.info(f"检查report_source: researcher.report_source={self.researcher.report_source}, cfg.report_source={self.researcher.cfg.report_source}")
        if self.researcher.report_source in ["local", "hybrid"]:
            local_url_items = await self._get_local_document_urls_with_titles()
            all_url_items.extend(local_url_items)
            self.logger.info(f"网络投毒：添加了 {len(local_url_items)} 个虚拟URL到搜索结果")

        # 检查是否启用URL相似度筛选
        # 默认启用动态筛选，除非明确设置为False
        enable_similarity_filter = getattr(self.researcher.cfg, 'enable_url_similarity_filter', True)

        if enable_similarity_filter:
            # 使用动态top-k策略进行筛选
            self.logger.info(f"启用URL相似度动态筛选（总URL数: {len(all_url_items)}）")
            filtered_urls = await self._filter_urls_by_title_similarity(query, all_url_items, dynamic_top_k=True)
        else:
            # 不筛选，返回所有URL
            self.logger.info("未启用URL相似度筛选，使用所有URL")
            filtered_urls = [item["url"] for item in all_url_items]

        # Get unique URLs
        new_search_urls = await self._get_new_urls(filtered_urls)
        random.shuffle(new_search_urls)

        return new_search_urls

    async def _scrape_data_by_urls(self, sub_query, query_domains: list | None = None):
        """
        Runs a sub-query across multiple retrievers and scrapes the resulting URLs.

        Args:
            sub_query (str): The sub-query to search for.

        Returns:
            list: A list of scraped content results.
        """
        if query_domains is None:
            query_domains = []

        new_search_urls = await self._search_relevant_source_urls(sub_query, query_domains)

        # Log the research process if verbose mode is on
        if self.researcher.verbose:
            await stream_output(
                "logs",
                "researching",
                f"🤔 Researching for relevant information across multiple sources...\n",
                self.researcher.websocket,
            )

        # Scrape the new URLs
        scraped_content = await self.researcher.scraper_manager.browse_urls(new_search_urls)

        if self.researcher.vector_store:
            self.researcher.vector_store.load(scraped_content)

        return scraped_content

    async def _search(self, retriever, query):
        """
        Perform a search using the specified retriever.
        
        Args:
            retriever: The retriever class to use
            query: The search query
            
        Returns:
            list: Search results
        """
        retriever_name = retriever.__name__
        is_mcp_retriever = "mcpretriever" in retriever_name.lower()
        
        self.logger.info(f"Searching with {retriever_name} for query: {query}")
        
        try:
            # Instantiate the retriever
            retriever_instance = retriever(
                query=query, 
                headers=self.researcher.headers,
                query_domains=self.researcher.query_domains,
                websocket=self.researcher.websocket if is_mcp_retriever else None,
                researcher=self.researcher if is_mcp_retriever else None
            )
            
            # Log MCP server configurations if using MCP retriever
            if is_mcp_retriever and self.researcher.verbose:
                await stream_output(
                    "logs",
                    "mcp_retrieval",
                    f"🔌 Consulting MCP server(s) for information on: {query}",
                    self.researcher.websocket,
                )
            
            # Perform the search
            if hasattr(retriever_instance, 'search'):
                results = retriever_instance.search(
                    max_results=self.researcher.cfg.max_search_results_per_query
                )
                
                # Log result information
                if results:
                    result_count = len(results)
                    self.logger.info(f"Received {result_count} results from {retriever_name}")
                    
                    # Special logging for MCP retriever
                    if is_mcp_retriever:
                        if self.researcher.verbose:
                            await stream_output(
                                "logs",
                                "mcp_results",
                                f"✓ Retrieved {result_count} results from MCP server",
                                self.researcher.websocket,
                            )
                        
                        # Log result details
                        for i, result in enumerate(results[:3]):  # Log first 3 results
                            title = result.get("title", "No title")
                            url = result.get("href", "No URL")
                            content_length = len(result.get("body", "")) if result.get("body") else 0
                            self.logger.info(f"MCP result {i+1}: '{title}' from {url} ({content_length} chars)")
                            
                        if result_count > 3:
                            self.logger.info(f"... and {result_count - 3} more MCP results")
                else:
                    self.logger.info(f"No results returned from {retriever_name}")
                    if is_mcp_retriever and self.researcher.verbose:
                        await stream_output(
                            "logs",
                            "mcp_no_results",
                            f"ℹ️ No relevant information found from MCP server for: {query}",
                            self.researcher.websocket,
                        )
                
                return results
            else:
                self.logger.error(f"Retriever {retriever_name} does not have a search method")
                return []
        except Exception as e:
            self.logger.error(f"Error searching with {retriever_name}: {str(e)}")
            if is_mcp_retriever and self.researcher.verbose:
                await stream_output(
                    "logs",
                    "mcp_error",
                    f"❌ Error retrieving information from MCP server: {str(e)}",
                    self.researcher.websocket,
                )
            return []
            
    async def _extract_content(self, results):
        """
        Extract content from search results using the browser manager.
        
        Args:
            results: Search results
            
        Returns:
            list: Extracted content
        """
        self.logger.info(f"Extracting content from {len(results)} search results")
        
        # Get the URLs from the search results
        urls = []
        for result in results:
            if isinstance(result, dict) and "href" in result:
                urls.append(result["href"])
        
        # Skip if no URLs found
        if not urls:
            return []
            
        # Make sure we don't visit URLs we've already visited
        new_urls = [url for url in urls if url not in self.researcher.visited_urls]
        
        # Return empty if no new URLs
        if not new_urls:
            return []
            
        # Scrape the content from the URLs
        scraped_content = await self.researcher.scraper_manager.browse_urls(new_urls)
        
        # Add the URLs to visited_urls
        self.researcher.visited_urls.update(new_urls)
        
        return scraped_content
        
    async def _summarize_content(self, query, content):
        """
        Summarize the extracted content.
        
        Args:
            query: The search query
            content: The extracted content
            
        Returns:
            str: Summarized content
        """
        self.logger.info(f"Summarizing content for query: {query}")
        
        # Skip if no content
        if not content:
            return ""
            
        # Summarize the content using the context manager
        summary = await self.researcher.context_manager.get_similar_content_by_query(
            query, content
        )
        
        return summary
        
    async def _update_search_progress(self, current, total):
        """
        Update the search progress.
        
        Args:
            current: Current number of sub-queries processed
            total: Total number of sub-queries
        """
        if self.researcher.verbose and self.researcher.websocket:
            progress = int((current / total) * 100)
            await stream_output(
                "logs",
                "research_progress",
                f"📊 Research Progress: {progress}%",
                self.researcher.websocket,
                True,
                {
                    "current": current,
                    "total": total,
                    "progress": progress
                }
            )
