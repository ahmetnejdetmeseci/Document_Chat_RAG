import re

import numpy as np
import pytest


class FakeEmbeddings:
    name = "test/orthogonal-topics"
    dimension = 3
    token_limit = 12
    device = "cpu"

    def __init__(self, *_):
        pass

    def count(self, text):
        return len(text.split())

    def split(self, text, limit):
        words = text.split()
        return [" ".join(words[i:i+limit]) for i in range(0, len(words), limit)] or [""]

    def batch(self, texts):
        return np.array([self.embed(text) for text in texts], dtype=np.float32).reshape(-1, self.dimension)

    def embed(self, text):
        words = re.findall(r"\w+", text.casefold())
        values = np.array([words.count("library"), words.count("robot"), words.count("cafeteria")], dtype=np.float32)
        return values / np.linalg.norm(values) if np.any(values) else np.array([1, 0, 0], dtype=np.float32)


@pytest.fixture
def embedding():
    return FakeEmbeddings()
