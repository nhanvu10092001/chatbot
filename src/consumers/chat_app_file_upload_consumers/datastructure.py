from typing import Optional, TypedDict

import sentence_transformers
from langchain.chat_models import init_chat_model
from langchain.schema import Document

__all__ = ["RequestTemplate", "FinalDataExtracted", "SubFunction", "Function", "FunctionGroup"]

class RequestTemplate(TypedDict):
    excel: Optional[str]
    pdf: Optional[str]
    pptx: Optional[str]

class FinalDataExtracted:
    def __init__(
        self, 
        excel_extraction_result: dict = None,
        
        pdf_extraction_result: dict = None,
        pdf_extraction_result_openai: dict = None,
        
        text_extraction_result: dict = None,
        text_extraction_result_openai: dict = None,
    ):
        self.excel_extraction_result = excel_extraction_result
        
        self.pdf_extraction_result = pdf_extraction_result
        self.pdf_extraction_result_openai = pdf_extraction_result_openai
        
        self.text_extraction_result = text_extraction_result
        self.text_extraction_result_openai = text_extraction_result_openai

        self.vector_embedding_model = sentence_transformers.SentenceTransformer(
            "ibm-granite/granite-embedding-278m-multilingual"
        )
        
        self.context_summary = init_chat_model(
            model="gpt-4o-mini", model_provider="openai"
        )
    
    def __repr__(self):
        return (
            f"{self.__class__.__name__}(\n"
            f"  excel_extraction_result={self._short_repr(self.excel_extraction_result)},\n"
            f"  pdf_extraction_result={self._short_repr(self.pdf_extraction_result)},\n"
            f"  pdf_extraction_result_openai={self._short_repr(self.pdf_extraction_result_openai)},\n"
            f"  text_extraction_result={self._short_repr(self.text_extraction_result)},\n"
            f"  text_extraction_result_openai={self._short_repr(self.text_extraction_result_openai)}\n"
            f")"
        )

    def _short_repr(self, value):
        if value is None:
            return "None"
        value_str = str(value)
        return value_str if len(value_str) <= 100 else value_str[:97] + "..." 

    def vectorize_information(self, save_vectorstore_dir: str = "vectorstore_all_extracted_data"):
        documents: list[Document] = []
        sources = {
            "excel_extraction_result": self.excel_extraction_result,
            "pdf_extraction_result": self.pdf_extraction_result,
            "pdf_extraction_result_openai": self.pdf_extraction_result_openai,
            "text_extraction_result": self.text_extraction_result,
            "text_extraction_result_openai": self.text_extraction_result_openai,
        }

        return sources
    
    def get_context(self):
        return f"""{self.pdf_extraction_result_openai["MAIN_IDEA"]} and {self.text_extraction_result_openai['MAIN_IDEA']}"""

class SubFunction:
    def __init__(self, name, content, 工数_MD, API_MD):
        self.name = name
        self.content = content
        self.工数_MD = 工数_MD
        self.API_MD = API_MD

    def __repr__(self):
        return f"    SubFunction name={self.name} \n content={self.content})"

    def to_dict(self):
        return {
            'name': self.name,
            'content': self.content,
            '工数_MD': self.工数_MD,
            'API_MD': self.API_MD
        }

class Function:
    def __init__(self, name, content=None, 工数_MD=None, API_MD=None):
        self.name = name
        self.content = content
        self.sub_functions: list[SubFunction] = []
        self.工数_MD = 工数_MD
        self.API_MD = API_MD

    def add_sub_function(self, sub_function):
        if isinstance(sub_function, SubFunction):
            self.sub_functions.append(sub_function)
        else:
            raise ValueError("Expected a SubFunction instance")

    def __repr__(self):
        return f"Function: name={self.name} \n  content={self.content} \n sub_functions={self.sub_functions})"

    def to_dict(self):
        return {
            'name': self.name,
            'content': self.content,
            'sub_functions': [sub.to_dict() for sub in self.sub_functions],
            '工数_MD': self.工数_MD,
            'API_MD': self.API_MD
        }

class FunctionGroup:
    def __init__(self, name):
        self.name = name
        self.functions: list[Function] = []

    def to_dict(self):
        return {
            'name': self.name,
            'functions': [function.to_dict() for function in self.functions]
        }
    
    def add_function(self, function):
        if isinstance(function, Function):
            self.functions.append(function)
        else:
            raise ValueError("Expected a Function instance")

    def __repr__(self):
        return f"FunctionGroup(name={self.name} \n functions={self.functions})"
