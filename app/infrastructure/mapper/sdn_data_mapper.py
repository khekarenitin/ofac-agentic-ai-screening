from abc import abstractmethod

class SdnDataMapper:

    @abstractmethod
    def map_entity(self, source_record):
        pass
    