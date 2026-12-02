import unittest
from unittest.mock import Mock, patch

from backend.app.core.config import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_PASSAGE_PREFIX,
    EMBEDDING_QUERY_PREFIX,
)
from backend.app.services import embeddings


class EmbeddingServiceTests(unittest.TestCase):
    def setUp(self):
        embeddings.get_embedding_model.cache_clear()

    def tearDown(self):
        embeddings.get_embedding_model.cache_clear()

    def test_passage_and_query_prefixes_and_normalization(self):
        model = Mock()
        model.encode.return_value = [0.0] * EMBEDDING_DIMENSIONS

        with patch.object(embeddings, "get_embedding_model", return_value=model):
            self.assertEqual(
                len(embeddings.embed_passage("frame text")), EMBEDDING_DIMENSIONS
            )
            model.encode.assert_called_with(
                f"{EMBEDDING_PASSAGE_PREFIX}frame text",
                normalize_embeddings=True,
                convert_to_numpy=True,
            )

            self.assertEqual(
                len(embeddings.embed_query("find this")), EMBEDDING_DIMENSIONS
            )
            model.encode.assert_called_with(
                f"{EMBEDDING_QUERY_PREFIX}find this",
                normalize_embeddings=True,
                convert_to_numpy=True,
            )

    def test_model_factory_is_cached(self):
        model = object()

        with patch("sentence_transformers.SentenceTransformer", return_value=model) as load:
            self.assertIs(embeddings.get_embedding_model(), model)
            self.assertIs(embeddings.get_embedding_model(), model)

        load.assert_called_once()

if __name__ == "__main__":
    unittest.main()
