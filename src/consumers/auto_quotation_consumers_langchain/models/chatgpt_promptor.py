from .abs_process.abs_process import AbstractProcess
import json


class ChatGPTPromptor(AbstractProcess):
    def __init__(
        self,
    ):
        pass

    def _pre_process(self, input, **kwargs):
        return input

    def _main_process(self, input, **kwargs):

        prompt = """
        Based on the provided data:
        {input}
        and the specific requirements of the project:
        {input}, 
        please identify the tasks needed to complete the project. For each task, include a detailed description, the estimated effort (e.g., in hours or days), and any assumptions or dependencies. Then, create a comprehensive pricing table that includes:
        Task name
        Task description
        Estimated effort
        Cost per effort unit
        Total cost
        Ensure the pricing table is detailed, well-structured, and easy to understand, considering standard industry practices for similar projects.
        """
        messages = [
                {
                    "role": "system",
                    "content": "You are the best chatbot for enterprise project",
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ]
    

        return messages

    def _post_process(self, input, **kwargs):
        return input
