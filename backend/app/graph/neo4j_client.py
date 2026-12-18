"""Neo4j client connection and session management."""

from __future__ import annotations

import socket
from typing import Any, Optional
from urllib.parse import urlparse

from neo4j import Driver, GraphDatabase

from app.core.config import settings


class Neo4jClient:
    """Manages connections, transactions, and sessions with Neo4j."""

    def __init__(
        self,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        database: Optional[str] = None,
        connection_timeout: float = 1.5,
    ) -> None:
        self.uri = uri or settings.neo4j_uri
        self.auth = (user or settings.neo4j_user, password or settings.neo4j_password)
        self.database = database or settings.neo4j_database
        self.connection_timeout = connection_timeout
        self._driver: Optional[Driver] = None

    @property
    def driver(self) -> Driver:
        """Returns or lazily creates the Neo4j driver."""
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self.uri,
                auth=self.auth,
                max_connection_lifetime=3600,
                connection_timeout=self.connection_timeout,
            )
        return self._driver

    def close(self) -> None:
        """Closes any active driver connection."""
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    def execute_write(
        self, query: str, parameters: Optional[dict[str, Any]] = None
    ) -> list[dict[str, Any]]:
        """Executes a write transaction query with parameters."""
        with self.driver.session(database=self.database) as session:
            return session.execute_write(
                lambda tx: [record.data() for record in tx.run(query, parameters or {})]
            )

    def execute_read(
        self, query: str, parameters: Optional[dict[str, Any]] = None
    ) -> list[dict[str, Any]]:
        """Executes a read transaction query with parameters."""
        with self.driver.session(database=self.database) as session:
            return session.execute_read(
                lambda tx: [record.data() for record in tx.run(query, parameters or {})]
            )

    def _tcp_reachable(self, timeout: float = 0.4) -> bool:
        """Fast TCP socket probe so offline checks do not wait on driver retries."""
        parsed = urlparse(self.uri)
        host = parsed.hostname
        port = parsed.port or 7687
        if not host:
            return False
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    def ping(self) -> bool:
        """Returns True if Neo4j is reachable and responding."""
        if not self._tcp_reachable():
            return False
        try:
            self.driver.verify_connectivity()
            return True
        except Exception:
            return False
