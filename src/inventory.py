"""Tiny demo module used for the best-save pull request."""


def reserve(stock, quantity):
    """Reserve quantity units; return remaining stock, never below zero."""
    if quantity < 0:
        raise ValueError("quantity must not be negative")
    if quantity > stock:
        raise ValueError("not enough stock")
    return stock - quantity
