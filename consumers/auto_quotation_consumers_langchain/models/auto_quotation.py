from openai import OpenAI
from .chatgpt_generator import ChatGPTGenerator
from .chatgpt_promptor import ChatGPTPromptor



class AutoQuotation:
    def __init__(self, openai_api_key):
        self._promptor = ChatGPTPromptor()
        self._generator = ChatGPTGenerator(openai_api_key=openai_api_key)
    
    def process(self, input, **kwargs):
        prompt = self._promptor.process(input, **kwargs)
        return self._generator.process(prompt, **kwargs)