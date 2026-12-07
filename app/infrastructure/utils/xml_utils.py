class XmlUtils:

    NAMESPACE = (
        "https://sanctionslistservice.ofac.treas.gov/api/"
        "PublicationPreview/exports/ENHANCED_XML"
    )

    @staticmethod
    def get_text(parent, tag_name):
        element = parent.find(
            f"{{{XmlUtils.NAMESPACE}}}{tag_name}"
        )

        if element is not None and element.text is not None:
            return element.text.strip()

        return None

    @staticmethod
    def get_attribute(parent, tag_name, attribute_name):
        element = parent.find(
            f"{{{XmlUtils.NAMESPACE}}}{tag_name}"
        )

        if element is not None:
            return element.get(attribute_name)

        return None