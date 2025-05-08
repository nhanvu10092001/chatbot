from  .abs_process.abs_process import AbstractProcess
from openai import OpenAI
from const import EMBEDDING_MODEL_NAME


class OPenAIEmbedding(AbstractProcess):
    def __init__(self, openai_api_key):
        self._openai_client = OpenAI(api_key=openai_api_key)
        self._embedding_model_name = EMBEDDING_MODEL_NAME
    def _pre_process(self, input, **kwargs):
        return input
    
    def _main_process(self, input, **kwargs):
        response = self._openai_client.embeddings.create(
            input=input,
            model=self._embedding_model_name
        )
        return response.data[0].embedding
    def _post_process(self, input, **kwargs):
        return input