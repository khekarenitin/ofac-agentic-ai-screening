from app.infrastructure.repository.base_repository import BaseRepository


class AddressPartRepository(BaseRepository):
    table_name = "ofac_address_part"