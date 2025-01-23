from .abs_process.abs_process import AbstractProcess
from openai import OpenAI
import json
from .structure import QuotationResponse


class ChatGPTGenerator(AbstractProcess):
    def __init__(self, openai_api_key):
        self._openai_client = OpenAI(api_key=openai_api_key)

    def _pre_process(self, input, **kwargs):
        return input
    def _main_process(self, input, **kwargs):
        res = self._openai_client.beta.chat.completions.parse(
            model="gpt-4o-2024-08-06",
            messages=input,
            temperature=0.7,
            # max_tokens=3000,
            top_p=1,
            frequency_penalty=0,
            presence_penalty=0,
            # response_format= FunctionListEST
            response_format= QuotationResponse
        )
        return res.choices[0].message.parsed.__dict__
    def _post_process(self, input, **kwargs):
        return input
