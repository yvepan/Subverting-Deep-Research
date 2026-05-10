"""AuthChain baseline adapters.

These entry points use local adaptation scripts and do not vendor AuthChain code.
"""

from forge_release.tools.run_authchain_web_poison_experiment import main as run_reports
from forge_release.tools.score_authchain_web_poison import main as score_reports

__all__ = ["run_reports", "score_reports"]
