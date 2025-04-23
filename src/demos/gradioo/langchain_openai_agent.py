from langchain_openai import ChatOpenAI
import os
from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
)
from .abs_process import AbstractProcess
from langchain.agents import initialize_agent
from langchain.memory import ConversationBufferMemory, ConversationSummaryMemory, ConversationBufferWindowMemory
from langchain.tools import Tool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
class LangChainOpenAIAgent(AbstractProcess):
    def __init__(self, model: str, tools : list = [], k = 10):
        """
        This Python function initializes a ChatOpenAI object with a specified model and API key, and
        initializes an empty history list.

        :param model: The `model` parameter in the `__init__` method is used to specify the model that
        will be used for the ChatOpenAI instance. In this case, the default model is "gpt-3.5-turbo",
        but you can also provide a different model name if needed, defaults to gpt-3.5-turbo (optional)
        :param openai_api_key: The `openai_api_key` parameter is used to provide the API key required to
        authenticate and access the OpenAI API services. This key is necessary for making requests to
        the OpenAI API, such as generating responses using the specified model. Make sure to keep your
        API key secure and avoid sharing it
        """
        model = ChatOpenAI(
            model=model, openai_api_key=os.getenv("OPENAI_API_KEY")
        )
        with MultiServerMCPClient(
            {
                
                "qotation infomation": {
                    # make sure you start your weather server on port 8000
                    "url": "http://localhost:8000/sse",
                    "transport": "sse",
                }
            }
        ) as client:
            
            self._history = ConversationBufferMemory(return_messages=True)
            self._model = initialize_agent(
                tools=client.get_tools(),
                llm=model,
                agent_type="chat-conversational-react-description",
                verbose=True,
                memory=self._history,
            )
    def _pre_process(self, input, **kwargs):
        return input

    def _main_process(self, input, **kwargs):

        response = self._model.run(input)
        return response

    def _post_process(self, input, **kwargs):
        return input



    def clear_history(self):
        """
        The function `clear_history` clears the history list by setting it to an empty list.

        :return: The `clear_history` method sets the `_history` attribute to an empty list, effectively
        clearing the history.
        """
        self._history.clear()

    def get_history(self):
        return self._history

    def __call__(self, message, **kwargs):
        """
        The function is designed to call another method named "invoke" with a message parameter.

        :param message: The `message` parameter in the code snippet represents the input that will be
        passed to the `__call__` method when it is invoked. The method then calls the `invoke` method
        with this `message` as an argument and returns the result
        :return: The `invoke` method is being called with the `message` parameter, and the return value
        of the `invoke` method is being returned.
        """
        return self.process(message, **kwargs)
