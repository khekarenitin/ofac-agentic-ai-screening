
import logging
from datetime import date
from pathlib import Path

from app.infrastructure.database.connection import db_manager
from app.infrastructure.importer.import_service import SdnImportService
from app.infrastructure.repository.dataset_repository import DatasetRepository
from app.infrastructure.repository.reference_value_repository import ReferenceValueRepository
from app.infrastructure.repository.feature_type_repository import FeatureTypeRepository
from app.infrastructure.repository.entity_repository import EntityRepository

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger(__name__)


def main():

    project_root = Path(__file__).resolve().parents[2]

    xml_file = (
        project_root
        / "data"
        / "ofac"
        / "enhanced"
        / "sdn_enhanced.xml"
    )

    db_manager.open_pool()

    try:
        importer = SdnImportService(
            dataset_repository=DatasetRepository(),
            reference_value_repository=ReferenceValueRepository(),
            feature_type_repository=FeatureTypeRepository(),
            entity_repository=EntityRepository(),
            batch_size=500
        )

        dataset_id = importer.import_file(
            file_path=str(xml_file),
            data_as_of=date.today()
        )

        logger.info(
            "Single entity import successful. dataset_id=%s",
            dataset_id
        )

    finally:
        db_manager.close_pool()


if __name__ == "__main__":
    main()
