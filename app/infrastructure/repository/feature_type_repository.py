from app.infrastructure.repository.base_repository import BaseRepository


class FeatureTypeRepository(BaseRepository):
    table_name = "ofac_feature_type"

    def get_by_type(self, feature_type: str):
        return self.get_by_column("type", feature_type)