"""The agent-prompt suite (pytest + DeepEval).

DeepEval's privacy settings are set here, when the package is first imported: that is before
any module of the suite (conftest.py, metrics.py, ...) imports deepeval, whichever pytest
loads first. The Make targets set them as well; these defaults cover running pytest directly.
"""

import os

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
os.environ.setdefault("DEEPEVAL_DISABLE_DOTENV", "1")
