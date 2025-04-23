import json
import os
import uuid
from typing import List

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from langchain_core.documents import Document
from langchain_elasticsearch import ElasticsearchStore
from langchain_openai import OpenAIEmbeddings

from consumers.auto_quotation_consumers.api.api_utils import *
from consumers.auto_quotation_consumers.auto_data_extraction import est_reconstruct_fnc

app = FastAPI()
elastic_vector = elastic_vector_store()

@app.post("/database-extractor", response_model=dict)
async def database_extractor(
    data_file: UploadFile = File(...),
    context_files: List[UploadFile] = File(...)
):
    request_data = save_uploaded_files(data_file=data_file, context_files=context_files)

    result = extract_data(request_data, use_open_ai=True, is_summary = False).vectorize_information()
    return {"message": "Extraction complete", "result": result}


@app.post("/elastic-database-embedding", response_model=dict)
async def elastic_database_embedding(
    data_file: UploadFile = File(...),
    context_files: List[UploadFile] = File(...)
):
    request_data = save_uploaded_files(data_file=data_file, context_files=context_files)
    result = extract_data(request_data, use_open_ai=True)
    document = Document(
        page_content=f"{result.text_extraction_result_openai} \n {result.pdf_extraction_result_openai}",
        metadata={"pricing": json.dumps(result.excel_extraction_result)},
    )
    
    store_id = str(uuid4())
    elastic_vector.add_documents(documents=[document], ids=store_id)
    
    return {"message": "Extraction complete", "document_id": store_id}


@app.post("/elastic-retrieve-embedding", response_model=dict)
async def elastic_retrieve_embedding(
    context_files: List[UploadFile] = File(...)
):
    request_data = save_uploaded_files(context_files=context_files)

    for _, v in request_data.items():
        if v is not None:
            base_dir = v.replace(v.split('/')[-1], '')
    if base_dir is None:
        raise HTTPException(status_code=400, detail="Please provide context files (pdf or pptx)")
    
    query_context = extract_data(request_data, use_open_ai=True, is_summary = True).get_context()
    result_query = elastic_vector.similarity_search(query=query_context, k=1)
    
    reconstructor = est_reconstruct_fnc(json_file = json.loads(result_query[-1].metadata['pricing']), sheet_name = "Offshore_Function List")
    excel_file = reconstructor.reconstruct
    excel_file.save(os.path.join(base_dir, "estimation_excel_prediction.xlsx"))
    
    
    return FileResponse(os.path.join(base_dir, "estimation_excel_prediction.xlsx"), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', filename="estimation_excel_prediction.xlsx")

@app.get("/")
async def read_root():
    return {"message": "Welcome to FastAPI!"}
