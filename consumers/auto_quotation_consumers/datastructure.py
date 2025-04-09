import json

import sentence_transformers
from langchain.embeddings import OpenAIEmbeddings
from langchain.schema import Document
from langchain.vectorstores import FAISS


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

        for source_name, content in sources.items():
            if content is not None:
                json_text = json.dumps(content, ensure_ascii=False, indent=2)
                doc = Document(page_content=json_text, metadata={"source": source_name})
                documents.append(doc)

        if not documents:
            print("No documents to vectorize.")
            return None

        vectorstore = FAISS.from_documents(documents, self.vector_embedding_model)
        vectorstore.save_local(save_vectorstore_dir)
        print(f"Vectorstore saved to: {save_vectorstore_dir}")          
        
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
