import logging
import os
import stat
from logging.handlers import RotatingFileHandler
from pathlib import Path


class _PrivateRotatingHandler(RotatingFileHandler):
    def _open(self):
        def private_open(path, flags):
            fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            try:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid()
                    or info.st_nlink != 1
                ):
                    raise OSError("Asyncio log must be a private regular file")
                os.fchmod(fd, 0o600)
            except BaseException:
                os.close(fd)
                raise
            return fd

        return open(
            self.baseFilename, "a", encoding="utf-8", opener=private_open
        )


class AuditLog:
    def __init__(self, directory: Path) -> None:
        self._handler = _PrivateRotatingHandler(
            directory / "asyncio.log", maxBytes=1024 * 1024, backupCount=3
        )
        self._handler.setFormatter(
            logging.Formatter("%(asctime)s %(message)s")
        )
        self.logger = logging.Logger("Asyncio.audit", level=logging.INFO)
        self.logger.addHandler(self._handler)
        self.logger.info("Asyncio moderation audit started")

    def close(self) -> None:
        self.logger.removeHandler(self._handler)
        self._handler.close()
