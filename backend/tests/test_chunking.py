from dataclasses import replace

import numpy as np
import pytest

from app.services.document_parser import Page, clean, parse_text
from app.services.fixed_chunker import FixedChunker
from app.services.semantic_chunker import ChunkOptions, SemanticChunker, adjacent_cosines
from app.services.sentence_splitter import Sentence, split_sentences


def test_split_pages_and_abbreviations():
    pages = [Page(1, clean("Dr. Singh opened the lab. It cost 2.5 credits.\n\nNext paragraph.")), Page(2, "New page.")]
    assert split_sentences(pages) == [
        Sentence("Dr. Singh opened the lab.", 1), Sentence("It cost 2.5 credits.", 1),
        Sentence("Next paragraph.", 1), Sentence("New page.", 2),
    ]


def test_empty_text(tmp_path, embedding):
    file = tmp_path / "empty.txt"
    file.write_text(" \n\n \t")
    assert SemanticChunker(embedding).split(split_sentences(parse_text(file)), ChunkOptions()).chunks == []


def test_cosine():
    assert adjacent_cosines(np.array([[2, 0], [3, 0], [0, 1], [0, -4]])) == pytest.approx([1, 0, -1])


@pytest.mark.parametrize("breakpoint", ["fixed", "percentile"])
def test_semantic_boundary_and_page_metadata(embedding, breakpoint):
    units = [Sentence("Library hours.", 1), Sentence("Library cards.", 2),
             Sentence("Robot competition.", 2), Sentence("Robot training.", 3)]
    result = SemanticChunker(embedding).split(units, ChunkOptions(
        breakpoint=breakpoint, distance_percentile=50, min_tokens=2, max_tokens=10, sentence_buffer=0
    ))
    assert result.similarities == pytest.approx([1, 0, 1])
    assert result.semantic_boundaries == [2]
    assert [(chunk["start_page"], chunk["end_page"]) for chunk in result.chunks] == [(1, 2), (2, 3)]
    assert result.chunks[1]["boundary_distance"] == pytest.approx(1)


def test_flat_percentile_has_no_breaks(embedding):
    result = SemanticChunker(embedding).split([Sentence("Library news.", 1)] * 4,
        ChunkOptions(breakpoint="percentile", min_tokens=1, sentence_buffer=0))
    assert result.semantic_boundaries == []


def test_buffer_changes_similarity(embedding):
    units = [Sentence("Library.", 1), Sentence("Robot.", 1), Sentence("Robot.", 1)]
    options = ChunkOptions(min_tokens=1, sentence_buffer=0)
    chunker = SemanticChunker(embedding)
    assert chunker.split(units, options).similarities[0] == 0
    assert chunker.split(units, replace(options, sentence_buffer=1)).similarities[0] > 0.8


def test_fixed_size_and_small_tail(embedding):
    units = [Sentence("A few words", 1)] * 3 + [Sentence("tail", 2)]
    result = FixedChunker(embedding).split(units, ChunkOptions(min_tokens=4, max_tokens=7))
    assert result.similarities == []
    assert [chunk["token_count"] for chunk in result.chunks] == [6, 4]


def test_oversize_and_model_limit(embedding):
    result = FixedChunker(embedding).split([Sentence("word " * 29, 9)], ChunkOptions(min_tokens=2, max_tokens=200))
    assert sum(chunk["token_count"] for chunk in result.chunks) == 29
    assert all(2 <= chunk["token_count"] <= embedding.token_limit for chunk in result.chunks)
    assert all(chunk["start_page"] == 9 for chunk in result.chunks)
    assert embedding.batch([chunk["text"] for chunk in result.chunks]).shape == (3, 3)
