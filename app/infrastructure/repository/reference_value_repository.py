from app.infrastructure.repository.base_repository import BaseRepository


class ReferenceValueRepository(BaseRepository):
    table_name = "ofac_reference_value"

    def get_by_reference_type(self, reference_type: str):
        return self.get_by_column("reference_type", reference_type)