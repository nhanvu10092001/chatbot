import os
from typing import Optional, TypedDict
from uuid import uuid4

from fastapi import File, HTTPException, UploadFile
from langchain_core.documents import Document
from langchain_elasticsearch import ElasticsearchStore
from langchain_openai import OpenAIEmbeddings

from consumers.auto_quotation_consumers.auto_data_extraction import (
    Auto_pdf_pptx_Extraction,
    AutoDataExtraction,
)
from consumers.auto_quotation_consumers.datastructure import FinalDataExtracted

MODEL_NAMES = "text-embedding-3-large"
ALLOWED_EXTENSIONS = {'.xlsx', '.pptx', '.pdf'}
UPLOAD_FOLDER = "consumers/auto_quotation_consumers/uploads"

class RequestTemplate(TypedDict):
    excel: Optional[str]
    pdf: Optional[str]
    pptx: Optional[str]


def extract_data(request: RequestTemplate, use_open_ai: bool = False, is_summary: bool = False):
    save_dir = 'logs'
    for key in request.keys():
        if request.get(key):
            save_dir = request.get(key).replace(request.get(key).split("/")[-1], "images")
            break
    if save_dir == 'logs':
        raise ValueError
    auto_data_extraction = AutoDataExtraction(
        excel_dir=request.get("excel"),
        pdf_dir=request.get("pdf"),
        pptx_dir=request.get("pptx"),
        save_dir = save_dir,
        use_open_ai = use_open_ai,
        is_summary = is_summary
    )
    return auto_data_extraction.extract()

def elastic_vector_store() -> ElasticsearchStore:
    embeddings = OpenAIEmbeddings(model=MODEL_NAMES)

    elastic_vector_search = ElasticsearchStore(
        es_url="https://0.0.0.0:9200",
        index_name="langchain_index",
        embedding=embeddings,
        es_user="elastic",
        es_password="",
        es_params={
            "verify_certs": False
        }
    )
   
    return elastic_vector_search

def validate_file_extension(filename: str):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"File type '{ext}' not allowed.")
    return ext

def save_uploaded_files(
    data_file: UploadFile = None, 
    context_files: list[UploadFile] = None
):
    prefix = uuid4().hex[:4]
    upload_dir = os.path.join(UPLOAD_FOLDER, prefix)
    os.makedirs(upload_dir, exist_ok=True)

    file_paths = {"excel": None, "pdf": None, "pptx": None}

    if data_file:
        validate_file_extension(data_file.filename)
        file_paths["excel"] = os.path.join(upload_dir, data_file.filename)
        with open(file_paths["excel"], "wb") as f:
            f.write(data_file.file.read())

    if context_files:
        for file in context_files:
            ext = validate_file_extension(file.filename)
            file_path = os.path.join(upload_dir, file.filename)
            with open(file_path, "wb") as f:
                f.write(file.file.read())

            if ext == ".pdf":
                file_paths["pdf"] = file_path
            elif ext == ".pptx":
                file_paths["pptx"] = file_path
    else:
        raise HTTPException(status_code=400, detail="Please provide context files (pdf or pptx)")

    return file_paths
