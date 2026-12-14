"""Errors safe to map at the MCP boundary."""


class ModelUnavailable(Exception):
    def __init__(self) -> None:
        super().__init__("The recommendation model could not complete this request.")


class UnsupportedRequirement(Exception):
    def __init__(self) -> None:
        super().__init__("This plan's requirement is no longer supported.")
