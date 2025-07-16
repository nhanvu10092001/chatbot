import json
# from dotenv import load_dotenv
# load_dotenv()
import os
import uuid
from typing import List
from structure import  Query
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import JSONResponse
from langchain_core.documents import Document

from api_utils import *


app = FastAPI( debug=True)
elastic_vector = elastic_vector_store()


@app.get("/database_extractor", response_model=dict, deprecated= True)
async def database_extractor(
    data_file: UploadFile = File(...), context_files: List[UploadFile] = File(...)
):
    """
    The function `database_extractor` processes uploaded files to extract data using OpenAI and returns
    the result.
    
    :param data_file: The `data_file` parameter is of type `UploadFile` and represents a single file
    that is uploaded as part of the request
    :type data_file: UploadFile
    :param context_files: The `context_files` parameter in the `database_extractor` function is a list
    of `UploadFile` objects. These files are uploaded by the user and passed to the function for
    processing. The function `save_uploaded_files` is called with both `data_file` and `context_files`
    as arguments
    :type context_files: List[UploadFile]
    :return: The function `database_extractor` is returning a dictionary with two keys: "message" and
    "result". The value associated with the "message" key is "Extraction complete", and the value
    associated with the "result" key is the result of vectorizing the extracted data using the
    `extract_data` function with specific parameters.
    """
    request_data = save_uploaded_files(data_file=data_file, context_files=context_files)

    result = extract_data(
        request_data, use_open_ai=True, is_summary=False
    ).vectorize_information()
    return {"message": "Extraction complete", "result": result}


@app.post("/elastic_database_embedding", response_model=dict)
async def elastic_database_embedding(
    data_file: UploadFile = File(...), context_files: List[UploadFile] = File(...)
):
    """
    The function `elastic_database_embedding` processes uploaded files, extracts data using OpenAI,
    creates a document, stores it in an elastic database with a unique ID, and returns a message with
    the document ID.
    
    :param data_file: The `data_file` parameter in the `elastic_database_embedding` function is expected
    to be an uploaded file containing data that will be used for extraction and storage in an
    Elasticsearch database
    :type data_file: UploadFile
    :param context_files: The `context_files` parameter in the `elastic_database_embedding` function is
    a list of UploadFile objects. These files are uploaded by the user and are used as context or
    additional information for the data extraction process. The function saves these uploaded context
    files along with the main data file before extracting data from
    :type context_files: List[UploadFile]
    :return: The function `elastic_database_embedding` returns a dictionary with two keys: "message" and
    "document_id". The value associated with the "message" key is a string "Extraction complete", and
    the value associated with the "document_id" key is a unique identifier generated using `uuid4()`
    function.
    """
    request_data = save_uploaded_files(data_file=data_file, context_files=context_files)
    result = extract_data(request_data, use_open_ai=True)
    document = Document(
        page_content=f"{result.text_extraction_result_openai} \n {result.pdf_extraction_result_openai}",
        metadata={"estimate": str(result.excel_extraction_result)},
    )

    store_id = str(uuid4())
    elastic_vector.add_documents(documents=[document], ids=[store_id])

    return {"message": "Extraction complete", "document_id": store_id}


@app.get("/elastic_query", deprecated=True)
async def elastic_retrieve_embedding(query: Query ):
    """
    This Python function retrieves an embedding from an Elasticsearch index based on context files,
    processes the data, performs a similarity search, reconstructs an Excel file, and returns the
    reconstructed file as a response.
    
    :param context_files: The `elastic_retrieve_embedding` function is an asynchronous function that
    retrieves an embedding from an Elasticsearch database based on the context files provided. Here's a
    breakdown of the function and its parameters:
    :type context_files: List[UploadFile]
    :return: The function `elastic_retrieve_embedding` returns a FileResponse object containing the path
    to the generated Excel file, with the specified media type and filename.
    """
    
    result_query = elastic_vector.similarity_search(query=query.query, k=query.k)

    
    
    return JSONResponse(
        content={
            "message": "Extraction complete",
            "result": result_query[0].page_content,
            "metadata": [result_query[i].metadata for i in range(len(result_query))],
        }
    )

@app.get("/")
async def read_root():
    return {"message": "Welcome to FastAPI!"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host=os.getenv("FASTAPI_HOST"), port=int(os.getenv("FASTAPI_PORT")), reload=True)