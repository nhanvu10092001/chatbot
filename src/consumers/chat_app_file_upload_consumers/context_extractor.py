import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Literal, Optional, Union

import cv2
import dotenv
import numpy as np
import openpyxl
import sentence_transformers
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chat_models import init_chat_model
from langchain.schema import Document
from langchain_community.document_loaders.image import UnstructuredImageLoader
from llama_index.core.schema import ImageDocument
from llama_index.multi_modal_llms.openai import OpenAIMultiModal
from pdf2image import convert_from_bytes, convert_from_path

from .datastructure import FinalDataExtracted, Function, FunctionGroup, SubFunction

dotenv.load_dotenv()

def _convert_pdf_pptx_to_images_from_bytes(file_bytes: bytes, saved_image_path: str, suffix: str) -> list[np.ndarray]:
    list_dir_extracted = []
    if suffix == ".pdf":
        images = convert_from_bytes(file_bytes.read(), fmt='png')

    elif suffix == ".pptx":
        with NamedTemporaryFile(delete=False, suffix=".pptx") as tmp_pptx:
            tmp_pptx.write(file_bytes.getvalue())
            tmp_pptx.flush()

            subprocess.run([
                "libreoffice", "--headless", "--convert-to", "pdf", tmp_pptx.name,
                "--outdir", saved_image_path
            ], check=True)

            images = convert_from_path(os.path.join(saved_image_path, os.path.basename(tmp_pptx.name).replace(".pptx", ".pdf")), fmt='png')
            os.remove(os.path.join(saved_image_path, os.path.basename(tmp_pptx.name).replace(".pptx", ".pdf")))
    for idx, image in enumerate(images):
        image.save(os.path.join(saved_image_path, f"page_{idx}.png"))
        list_dir_extracted.append(os.path.join(saved_image_path, f"page_{idx}.png"))
        
    return list_dir_extracted

class Auto_pdf_pptx_Extraction:
    def __init__(self, file_bytes: bytes, suffix: str, saved_image_path: str, use_open_ai=False, is_summary=False):
        self.images_path = _convert_pdf_pptx_to_images_from_bytes(file_bytes, saved_image_path, suffix)
        
        self.langchain_unstructured_image_loader = [
            UnstructuredImageLoader(
                file_path=path,
                mode="elements",
                languages=["jpn", "eng", "vi"]
            ) for path in self.images_path
        ]

        self.image_documents = [
            ImageDocument(image_path=path) for path in self.images_path
        ]
        
        self.use_open_ai = use_open_ai
        self.openai_multi_modal = OpenAIMultiModal(
            model="gpt-4o-mini", api_key=os.environ["OPENAI_API_KEY"], max_new_tokens=1000
        )
        self.PROMPT = (
            "You are an AI assistant that extracts structured data from image documents. "
            "Your response must be a valid JSON object only, with no explanation or extra text. "
            "Enclose the JSON output between the tags <json> and </json> for easy extraction.\n\n"
            "Example:\n"
            "<json>\n"
            "{ \"key\": \"value\" }\n"
            "</json>\n\n"
            "Now extract and return the information from the image document and translate them into English."
        )
        if is_summary:
            self.PROMPT += "\n\nSummarize the context of the document in 1 sentence. Format: MAIN_IDEA: ...."

    def decorate_openai_api_response(self, text):
        match = re.search(r"<json>\s*(\{.*?\})\s*</json>", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as e:
                print("Error parsing JSON:", e)
        return None
    
    @property
    def extract(self) -> tuple[Dict[str, str], Optional[Dict[str, Any]]]:
        text_extraction_result = {}
        
        for idx, loader in enumerate(self.langchain_unstructured_image_loader):
            page_key = f"page_{idx + 1}"
            text_extraction_result[page_key] = ''
            
            try:
                docs = loader.load()
                for doc in docs:
                    if doc.page_content:
                        text_extraction_result[page_key] += doc.page_content
            except Exception as e:
                print(f"Error extracting text from {page_key}: {e}")
                continue

        if self.use_open_ai:
            response = self.openai_multi_modal.complete(self.PROMPT, self.image_documents)
            structured_json = self.decorate_openai_api_response(response.text)
            return text_extraction_result, structured_json
        
        # todo: clean up
        for path in self.images_path:
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.isfile(path):
                os.remove(path)
                
        return text_extraction_result, None
        
class AutoExcelExtraction:
    def __init__(self, excel_bytes: bytes, sheet_name: str):
        self.workbook = openpyxl.load_workbook(excel_bytes)
        self.sheet_name = sheet_name
    
    @property
    def extract(self) -> Dict[str, Any]:
        if self.sheet_name == 'Estimation + Assumption':
            return self._extract_estimation_assumption()
        elif self.sheet_name == 'Offshore_Function List':
            return self._extract_offshore_function_list()
        elif self.sheet_name == 'Offshore_Schedule':
            return self._extract_offshore_schedule()
        else:
            raise ValueError(f"Unsupported sheet: {self.sheet_name}")
    
    def _extract_estimation_assumption(self):
        # TODO: Implement logic
        return None
        
    def _extract_offshore_function_list(self):
        ws = self.workbook['Offshore_Function List']
        required_fields = ["Function group", "Function", "Sub function", "Function contents", "工数 (MD)", "API(MD)"]
        information_retrieve = {}
        
        for target in ["Function group", "Function", "Sub function",	"Function contents", "工数 (MD)", "API(MD)"]:
            for idx, col in enumerate(ws.iter_cols(values_only=True)):
                if target in col:
                    information_retrieve[target] = col
        
        for key in required_fields:
            information_retrieve[key] = information_retrieve[key][3:]

        assert len(information_retrieve["Function group"]) == len(information_retrieve["Function"]) == len(information_retrieve["Sub function"]) == len(information_retrieve["Function contents"]) == len(information_retrieve["工数 (MD)"]) == len(information_retrieve["API(MD)"]), "Length of columns are not equal"
        
        num_rows = len(information_retrieve["Function group"])
        
        result = {}
        for i in range(num_rows):
            if information_retrieve["Function group"][i] is not None:
                function_group_name = information_retrieve["Function group"][i]
                if function_group_name not in result:
                    function_group = FunctionGroup(function_group_name)
                    result[function_group_name] = function_group
                else:
                    function_group = result[function_group_name]
            else:
                if information_retrieve["Function"][i] is not None:
                    function_name = information_retrieve["Function"][i]
                    existing_function = next((fn for fn in function_group.functions if fn.name == function_name), None)
                    if existing_function is None:
                        parent_fnc = Function(function_name, information_retrieve["Function contents"][i], 工数_MD=information_retrieve['工数 (MD)'][i], API_MD=information_retrieve['API(MD)'][i])
                        function_group.add_function(parent_fnc)
                    else:
                        parent_fnc = existing_function
                else:
                    if information_retrieve["Sub function"][i] is not None:
                        sub_fnc = SubFunction(information_retrieve["Sub function"][i], information_retrieve["Function contents"][i], 工数_MD=information_retrieve['工数 (MD)'][i], API_MD=information_retrieve['API(MD)'][i])
                        
                        parent_fnc.add_sub_function(sub_fnc)

        converted_rs = {}
        for k, v in result.items():
            converted_rs[k] = v.to_dict()
        
        return {k: v.to_dict() for k, v in result.items()}
    
    def _extract_offshore_schedule(self):
        # TODO: Implement logic
        return None

class AutoDataExtraction:
    def __init__(
        self,
        excel_file_bytes: Optional[bytes] = None,
        pdf_file_bytes: Optional[bytes] = None,
        pptx_file_bytes: Optional[bytes] = None,
        save_dir: str = "/tmp/data_extract",
        use_open_ai: bool = False,
        is_summary: bool = False
    ):
        os.makedirs(os.path.join(save_dir, "pptx"), exist_ok=True)
        os.makedirs(os.path.join(save_dir, "pdf"), exist_ok=True)

        self.excel_extractor = AutoExcelExtraction(excel_file_bytes, "Offshore_Function List") if excel_file_bytes and not is_summary else None

        self.pdf_extractor = Auto_pdf_pptx_Extraction(pdf_file_bytes, ".pdf", os.path.join(save_dir, "pdf"), use_open_ai, is_summary) if pdf_file_bytes else None

        self.pptx_extractor = Auto_pdf_pptx_Extraction(pptx_file_bytes, ".pptx", os.path.join(save_dir, "pptx"), use_open_ai, is_summary) if pptx_file_bytes else None

    def extract(self) -> FinalDataExtracted:
        return FinalDataExtracted(
            excel_extraction_result=self.excel_extractor.extract if self.excel_extractor else {},
            pdf_extraction_result=self.pdf_extractor.extract[0] if self.pdf_extractor else {},
            pdf_extraction_result_openai=self.pdf_extractor.extract[1] if self.pdf_extractor else None,
            text_extraction_result=self.pptx_extractor.extract[0] if self.pptx_extractor else {},
            text_extraction_result_openai=self.pptx_extractor.extract[1] if self.pptx_extractor else None
        )
