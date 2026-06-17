from abc import ABC, abstractmethod
from typing import Optional, Callable


class User(ABC):
    """Abstract base class for user interactions."""

    @abstractmethod
    def send_message(self, message: str) -> None:
        """Send message to user."""
        pass

    @abstractmethod
    def get_message(self) -> Optional[str]:
        """Get message from user. Returns None if no more messages."""
        pass


class SimulatedUser(User):
    """Simulated user with predefined messages."""

    def __init__(self, messages: list[str]):
        self.messages = messages
        self.current_index = 0
        self.received_messages = []

    def send_message(self, message: str) -> None:
        """Store received message."""
        self.received_messages.append(message)

    def get_message(self) -> Optional[str]:
        """Return next predefined message."""
        if self.current_index < len(self.messages):
            message = self.messages[self.current_index]
            self.current_index += 1
            return message
        return None


class CallbackUser(User):
    """User that delegates get_message to a callback function."""

    def __init__(self, get_message_callback: Callable[[], Optional[str]]):
        """
        Args:
            get_message_callback: Function that returns next message string or None
        """
        self.get_message_callback = get_message_callback
        self.received_messages = []

    def send_message(self, message: str) -> None:
        """Store received message."""
        self.received_messages.append(message)

    def get_message(self) -> Optional[str]:
        """Get next message by calling callback."""
        return self.get_message_callback()
