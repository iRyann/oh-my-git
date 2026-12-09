import os
import sys
import traceback
from enum import Enum


class ExceptionType(Enum):
    ERROR = 0
    WARNING = 1


def debug_enabled() -> bool:
    return os.environ.get("OMG_DEBUG", "").lower() not in ("", "0", "false", "no")


def make_safe(function: callable, resolve: callable = None) -> callable:
    """Wrap a function with omg's default error handling.

    Known omg errors are displayed nicely. Unexpected errors show a one line message,
    or the full traceback when debugging (`omg --debug ...` or OMG_DEBUG=1).
    """
    # imported lazily: the TUI is not needed to define exceptions
    from omg.core.tui.components import LOG_ERROR, LOG_WARNING, LOG_DEV_WARNING
    from omg.core.tui.colors import muted

    def safe_function(*args: any):
        try:
            return function(*args)

        except OmgException as exception:
            if debug_enabled():
                traceback.print_exc()
            if exception.exception_type == ExceptionType.ERROR:
                LOG_ERROR(exception)
            elif exception.exception_type == ExceptionType.WARNING:
                LOG_WARNING(exception)
            else:
                LOG_DEV_WARNING(exception)
                sys.exit(1)

            if exception.is_fatal:
                sys.exit(1)
            elif resolve is not None:
                return resolve(exception)

        except BrokenPipeError:
            # output piped into a command that stopped reading (e.g. `omg list | head`)
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            sys.exit(0)

        except Exception as exception:
            if debug_enabled():
                traceback.print_exc()
                LOG_ERROR(f"{type(exception).__name__}: {exception}")
            else:
                LOG_ERROR(f"The following error occured : {exception} "
                          f"{muted('(run with --debug for details)')}")
            sys.exit(1)

    return safe_function


class OmgException(Exception):
    def __init__(self, message: str, exception_type: ExceptionType = ExceptionType.ERROR,
                 is_fatal: bool = True):
        super().__init__(message)
        self.message = str(message)
        self.exception_type = exception_type
        self.is_fatal = is_fatal

    def __str__(self) -> str:
        return self.message


# backward compatibility for custom modules
__OMG_Exception = OmgException


def _messages():
    import omg.core.tui.components as components
    return components


class ModuleNotFoundException(OmgException):
    def __init__(self, module_name: str):
        super().__init__(_messages().MODULE_NOT_FOUND_MESSAGE(module_name))
        self.module_name = module_name


class ModuleEntryPointNotFoundException(OmgException):
    def __init__(self, module_name: str):
        super().__init__(_messages().MODULE_ENTRYPOINT_NOT_FOUND_MESSAGE(module_name))


class RepositoryAlreadyExistsException(OmgException):
    pass


class InvalidRepositoryDataStructureException(OmgException):
    pass


class RepositoryDoesNotExistsException(OmgException):
    pass


class SystemCallErrorException(OmgException):
    pass


class RepositoryNotFoundException(OmgException):
    pass


class CorruptedDataException(OmgException):
    pass


class PathDoesNotExistException(OmgException):
    def __init__(self, path: str):
        super().__init__(_messages().PATH_DOES_NOT_EXIST_MESSAGE(path))
