import logging
import sys
from pathlib import Path
from contextlib import contextmanager
from typing import Union


@contextmanager
def redirect_logging_to_file(log_file: Union[str, Path]):
    """
    Context manager to redirect both Python logging and stdout/stderr to a file.

    Args:
        log_file: Path to the log file

    Example:
        with redirect_logging_to_file("scenario_1.log"):
            print("This goes to the file")
            logger.info("This also goes to the file")
    """
    log_file = Path(log_file)

    # Setup file handler for Python logging
    file_handler = logging.FileHandler(log_file, mode="w")
    file_handler.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    file_handler.setFormatter(formatter)

    # Get root logger and add our handler
    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)

    # Redirect stdout and stderr
    log_file_handle = open(log_file, "a")
    original_stdout = sys.stdout
    original_stderr = sys.stderr
    sys.stdout = log_file_handle
    sys.stderr = log_file_handle

    try:
        yield
    finally:
        # Restore stdout and stderr
        sys.stdout = original_stdout
        sys.stderr = original_stderr
        log_file_handle.close()

        # Remove our file handler from root logger
        root_logger.removeHandler(file_handler)
        file_handler.close()
