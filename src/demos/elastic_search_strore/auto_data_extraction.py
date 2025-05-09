import sys

sys.path.insert(0, "./consumers/auto_quotation_consumers")

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, Literal, Optional, Union

import dotenv
import numpy as np
import openpyxl
from .datastructure import FinalDataExtracted, Function, FunctionGroup, SubFunction
from langchain_community.document_loaders.image import UnstructuredImageLoader
from llama_index.core.schema import ImageDocument
from llama_index.multi_modal_llms.openai import OpenAIMultiModal
from pdf2image import convert_from_path

dotenv.load_dotenv()

def _convert_pdf_pptx_to_images(input_path: str) -> list[np.ndarray]:
    if input_path.endswith('.pdf'):
        images = convert_from_path(input_path)
    elif input_path.endswith('.pptx'):
        # Use unoconv to convert pptx to pdf first
        pdf_path = input_path.replace('.pptx', '.pdf')
        subprocess.run([
            "libreoffice", "--headless", "--convert-to", "pdf", input_path, "--outdir", os.path.dirname(input_path)
        ], check=True)
        images = convert_from_path(pdf_path)
    else:
        raise ValueError("Unsupported file type. Only .pdf and .pptx are supported.")
    
    return images

class Auto_pdf_pptx_Extraction:
    def __init__(self, input_path: str, saved_image_path: str, use_open_ai: bool = False, is_summary: bool = False) -> None:
        self.input_path = input_path
        self.saved_image_path = saved_image_path
        self.images = _convert_pdf_pptx_to_images(input_path)
        self.save_images()
        self.langchain_unstructured_image_loader =[UnstructuredImageLoader(
            file_path=os.path.join(self.saved_image_path, image_path),
            mode="elements",
            languages=["jpn", "eng", "vi"]
        ) for image_path in os.listdir(self.saved_image_path)]
        
        self.use_open_ai = use_open_ai
        self.image_documents = [
            ImageDocument(image_path=os.path.join(self.saved_image_path, image_path))
            for image_path in os.listdir(self.saved_image_path)
        ]
        
        self.openai_multi_modal =  OpenAIMultiModal(
            model="gpt-4o-mini", api_key=os.environ["OPENAI_API_KEY"], max_new_tokens=1000
        )
        
        self.PROMPT = (
            "You are an AI assistant that extracts structured data from image documents. "
            "Your response must be a valid JSON object only, with no explanation or extra text. "
            "Enclose the JSON output between the tags <json> and </json> for easy extraction.\n\n"
            "Example:\n"
            "<json>\n"
            "{\n"
            "  \"key\": \"value\"\n"
            "}\n"
            "</json>\n\n"
            "Now extract and return the information from the image document and translate them into the english in the exact same format."
        )
        if is_summary:
            self.PROMPT += "\n\nSummarize the context of the document in 1 sentence. in this format: MAIN_IDEA: ...."

    def save_images(self) -> None:
        if self.saved_image_path:
            for idx, image in enumerate(self.images):
                image_path = os.path.join(self.saved_image_path, f"page_{idx + 1}.png")
                image.save(image_path, "PNG")

    def decorate_openai_api_response(self, text):
        match = re.search(r"<json>\s*(\{.*?\})\s*</json>", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as e:
                print("Error parsing JSON:", e)
        return None
    
    @property
    def extract(self) -> Dict[str, Any]:
        text_extraction_result = {}
        for idx, loader in enumerate(self.langchain_unstructured_image_loader):
            text_extraction_result[f"page_{idx + 1}"] = ''
            try:
                docs = loader.load()
                for doc in docs:
                    if doc.page_content:
                        text_extraction_result[f"page_{idx + 1}"] += doc.page_content
            except Exception as e:
                print(f"Error extracting text from page {idx + 1}: {e}")
                continue
        if self.use_open_ai:
            text_extraction_open_ai = self.decorate_openai_api_response(self.openai_multi_modal.complete(self.PROMPT, self.image_documents).text)
        
            return text_extraction_result, text_extraction_open_ai
        return text_extraction_result, None
        
class AutoExcelExtraction:
    def __init__(self, excel_dir: str, sheet_name: Literal['Estimation + Assumption', 'Offshore_Function List', 'Offshore_Schedule']) -> None:
        self.excel_dir = excel_dir
        self.sheet_name = sheet_name
        self.workbook = openpyxl.load_workbook(excel_dir)
    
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
        excel_dir: str,
        pdf_dir: str,
        pptx_dir: str,
        save_dir: str = "./consumers/auto_quotation_consumers/data/Dự án/Benchmark/Doc/images_converted/full_image",
        use_open_ai: bool = False,
        is_summary: bool = False
    ) -> None:
        if not os.path.exists(save_dir):
            os.makedirs(os.path.join(save_dir, "pptx"))
            os.makedirs(os.path.join(save_dir, "pdf"))
            
        self.excel_extractor = AutoExcelExtraction(
            excel_dir = excel_dir,
            sheet_name = "Offshore_Function List"
        ) if excel_dir and not is_summary else None
        
        self.pptx_extractor = Auto_pdf_pptx_Extraction(
            input_path = pptx_dir,
            saved_image_path = os.path.join(save_dir, "pptx"),
            use_open_ai=use_open_ai,
            is_summary = is_summary 
        ) if pptx_dir else None
        
        self.pdf_extractor = Auto_pdf_pptx_Extraction(
            input_path = pdf_dir,
            saved_image_path = os.path.join(save_dir, "pdf"),
            use_open_ai=use_open_ai,
            is_summary = is_summary 
        ) if pdf_dir else None

        # self.final_data_extracted = FinalDataExtracted(
        #     excel_extraction_result={},
        #     pdf_extraction_result={},
        #     text_extraction_result={},
        #     pdf_extraction_result_openai = {},
        #     text_extraction_result_openai = {}
        # )
        
    def extract(self) -> FinalDataExtracted:
        pdf_result = self.pdf_extractor.extract if self.pdf_extractor else ({}, {})
        pptx_result = self.pptx_extractor.extract if self.pptx_extractor else ({}, {})
        excel_result = self.excel_extractor.extract if self.excel_extractor else {}
        
        final_data_extracted = FinalDataExtracted(
            excel_extraction_result = excel_result,

            pdf_extraction_result = pdf_result[0],
            pdf_extraction_result_openai = pdf_result[1],

            text_extraction_result = pptx_result[0],
            text_extraction_result_openai = pptx_result[1],
        )
        
        return final_data_extracted 
    
    
class est_reconstruct_fnc:
    def __init__(self, json_file, sheet_name: Optional[Literal["Offshore_Function List", "Estimation + Assumption", "Offshore_Schedule"]] = "Offshore_Function List"):
        self.sheet_name = sheet_name
        if isinstance(json_file, str):
            with open(json_file, 'r', encoding='utf-8') as json_file:
                self.loaded_data = json.load(json_file)
        else:
            self.loaded_data = json_file
    
    @property
    def reconstruct(self) -> Dict[str, Any]:
        if self.sheet_name == 'Estimation + Assumption':
            return self._reconstruct_estimation_assumption()
        elif self.sheet_name == 'Offshore_Function List':
            return self._reconstruct_offshore_function_list()
        elif self.sheet_name == 'Offshore_Schedule':
            return self._reconstruct_offshore_schedule()
        else:
            raise ValueError(f"Unsupported sheet: {self.sheet_name}")
    
    def _reconstruct_estimation_assumption(self):
        raise NotImplementedError
    
    def _reconstruct_offshore_schedule(self):
        raise NotImplementedError
    
    def _reconstruct_offshore_function_list(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Offshore_Function List"

        required_fields = ["Function group", "Function", "Sub function", "Function contents", "工数 (MD)", "API(MD)"]
        ws.append(required_fields)
        
        for function_group_name, function_group in self.loaded_data.items():
            for function in function_group['functions']:
                function_group_name_cell = function_group_name
                function_name_cell = function["name"]
                function_contents_cell = function["content"]
                工数_MD_cell = function["工数_MD"]
                API_MD_cell = function["API_MD"]

                for sub_function in function.get("sub_functions", []):
                    sub_function_name_cell = sub_function["name"]
                    sub_function_contents_cell = sub_function["content"]
                    sub_function_工数_MD_cell = sub_function["工数_MD"]
                    sub_function_API_MD_cell = sub_function["API_MD"]

                    ws.append([function_group_name_cell, function_name_cell, sub_function_name_cell, 
                            sub_function_contents_cell, sub_function_工数_MD_cell, sub_function_API_MD_cell])

                if not function.get("sub_functions"):
                    ws.append([function_group_name_cell, function_name_cell, "", function_contents_cell, 工数_MD_cell, API_MD_cell])

        return wb