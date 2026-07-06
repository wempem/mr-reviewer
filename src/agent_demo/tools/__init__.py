from .example_tools import calculate, current_time, word_count
from .review_tools import grep, list_dir, read_file

# The default tool registry. Add new @tool functions here to expose them to the
# general-purpose agent.
ALL_TOOLS = [current_time, word_count, calculate]

# Tools the code-review agent uses to read the repo under review.
REVIEW_TOOLS = [read_file, grep, list_dir]
