
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.models.ofac_entity_sanctions_list import OfacEntitySanctionsList
    from app.domain.models.ofac_entity_program import OfacEntityProgram
    from app.domain.models.ofac_entity_sanctions_type import OfacEntitySanctionsType
    from app.domain.models.ofac_entity_legal_authority import OfacEntityLegalAuthority
    from app.domain.models.ofac_entity_name import OfacEntityName
    from app.domain.models.ofac_entity_address import OfacEntityAddress
    from app.domain.models.ofac_entity_feature import OfacEntityFeature
    from app.domain.models.ofac_identity_document import OfacIdentityDocument
    from app.domain.models.ofac_entity_relationship import OfacEntityRelationship


@dataclass
class OfacEntity:
    entity_id: str

    identity_id: Optional[str] = None
    entity_type: Optional[str] = None
    entity_type_ref_id: Optional[str] = None
    living_status: Optional[str] = None
    remarks: Optional[str] = None
    title: Optional[str] = None
    is_us_citizen: Optional[str] = None
    is_us_person: Optional[str] = None

    sanctions_lists: list["OfacEntitySanctionsList"] = field(default_factory=list)
    sanctions_programs: list["OfacEntityProgram"] = field(default_factory=list)
    sanctions_types: list["OfacEntitySanctionsType"] = field(default_factory=list)
    legal_authorities: list["OfacEntityLegalAuthority"] = field(default_factory=list)
    names: list["OfacEntityName"] = field(default_factory=list)
    addresses: list["OfacEntityAddress"] = field(default_factory=list)
    features: list["OfacEntityFeature"] = field(default_factory=list)
    identity_documents: list["OfacIdentityDocument"] = field(default_factory=list)
    relationships: list["OfacEntityRelationship"] = field(default_factory=list)
