from . import helpers, missing
from .helpers import decorate


def render():
    return decorate(helpers.label())
