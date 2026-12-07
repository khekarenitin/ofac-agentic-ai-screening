
import pytest

from app.infrastructure.repository.interfaces.repository import Repository


def test_repository_cannot_be_instantiated():
    with pytest.raises(TypeError):
        Repository()


def test_create_batch_is_abstract():
    class IncompleteRepository(Repository):
        def get_by_id(self, entity_id):
            return None

        def delete_by_id(self, entity_id):
            return 0

    with pytest.raises(TypeError):
        IncompleteRepository()


def test_get_by_id_is_abstract():
    class IncompleteRepository(Repository):
        def create_batch(self, records):
            return 0

        def delete_by_id(self, entity_id):
            return 0

    with pytest.raises(TypeError):
        IncompleteRepository()


def test_delete_by_id_is_abstract():
    class IncompleteRepository(Repository):
        def create_batch(self, records):
            return 0

        def get_by_id(self, entity_id):
            return None

    with pytest.raises(TypeError):
        IncompleteRepository()
