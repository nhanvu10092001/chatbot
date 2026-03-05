import mimetypes
from pathlib import Path
from typing import BinaryIO, TextIO, Union

import httpx
from fastapi import HTTPException

try:
    from .models import File
except ImportError:
    from llm_utils_rag.utils.models import File

from urllib.parse import parse_qs, urlparse

from langchain_community.document_loaders import (
    BSHTMLLoader,
    PyPDFLoader,
    TextLoader,
    UnstructuredExcelLoader,
    UnstructuredHTMLLoader,
    UnstructuredPDFLoader,
    UnstructuredPowerPointLoader,
    UnstructuredWordDocumentLoader,
)
from langchain_community.document_loaders.generic import GenericLoader
from langchain_community.document_loaders.parsers import LanguageParser
from langchain_text_splitters import Language


def is_s3_url(path: str) -> bool:
    """
    Check if a path is an S3 or S3-compatible (MinIO) URL.

    Detects:
    - s3:// protocol URLs
    - AWS S3 URLs (*.s3.amazonaws.com)
    - MinIO / S3-compatible presigned URLs (contain X-Amz-Algorithm query param)
    """
    if not isinstance(path, str):
        return False

    if path.startswith('s3://'):
        return True

    if 's3.amazonaws.com' in path or ('s3.' in path and 'amazonaws.com' in path):
        return True

    # MinIO / S3-compatible presigned URLs
    parsed = urlparse(path)
    if parsed.scheme in ('http', 'https'):
        qs = parse_qs(parsed.query)
        if 'X-Amz-Algorithm' in qs:
            return True

    return False


def infer_file_type_from_url(url: str) -> str:
    """
    Infer file type from S3 URL or file path.
    
    Args:
        url: S3 URL or file path
        
    Returns:
        File type string
    """
    # Parse URL to get the path component
    parsed = urlparse(url)
    path = parsed.path
    
    # Remove query parameters and get the last part of the path
    if '?' in path:
        path = path.split('?')[0]
    
    # Extract file extension
    if '.' in path:
        extension = '.' + path.split('.')[-1].lower()
    else:
        # Try to infer from Content-Type if available in query params
        extension = '.pdf'  # Default assumption for S3 URLs without extensions
    
    # Use existing detection logic
    temp_path = Path(f"temp{extension}")
    return detect_file_type(temp_path)


def get_filename_from_s3_url(url: str) -> str:
    """
    Extract filename from S3 URL.
    
    Args:
        url: S3 URL
        
    Returns:
        Extracted filename
    """
    parsed = urlparse(url)
    path = parsed.path
    
    # Remove leading slash and get the last part
    filename = path.strip('/').split('/')[-1]
    
    # If no extension, try to infer it
    if '.' not in filename and len(filename) > 0:
        # This might be a UUID or similar, default to PDF
        filename += '.pdf'
    elif not filename:
        filename = 'document.pdf'
    
    return filename


async def download_file_content(file_url: str) -> tuple[str, int, str]:
    """
    Download file from URL and return content as string
    
    Args:
        file_url: URL to download file from
        
    Returns:
        Tuple of (content_string, file_size, content_type)
        
    Raises:
        HTTPException: If download fails
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(file_url)
            response.raise_for_status()
            
            content_bytes = response.content
            content_type = response.headers.get('content-type', 'unknown')
            file_size = len(content_bytes)
            
            # Decode content to string
            try:
                content_string = content_bytes.decode('utf-8')
            except UnicodeDecodeError:
                # Try other common encodings
                for encoding in ['latin1', 'cp1252']:
                    try:
                        content_string = content_bytes.decode(encoding)
                        break
                    except UnicodeDecodeError:
                        continue
                else:
                    # If all encodings fail, use errors='ignore'
                    content_string = content_bytes.decode('utf-8', errors='ignore')
            
            return content_string, file_size, content_type
            
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to download file: HTTP {e.response.status_code}"
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=408,
            detail="File download timeout"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error downloading file: {str(e)}"
        )


def detect_file_type(file_input: Union[str, Path, BinaryIO, TextIO, File]) -> str:
    """
    Detect file type based on file extension, MIME type, URL, or database model.
    
    Args:
        file_input: Path to the file, URL, file object, or File dataclass object
        
    Returns:
        File type string ('text', 'pdf', 'html', 'docx', 'pptx', 'xlsx', 'unknown')
    """
    extension = ''
    mime_type = None
    
    # Handle File dataclass objects
    if isinstance(file_input, File):
        # Use documents_name to detect type
        if file_input.documents_name:
            file_path = Path(file_input.documents_name)
            extension = file_path.suffix.lower()
            mime_type, _ = mimetypes.guess_type(str(file_path))
        # Fallback to documents_path if available
        elif file_input.documents_path:
            return infer_file_type_from_url(file_input.documents_path)
        else:
            return 'unknown'
    
    # Handle database model objects (like SQLAlchemy models) or other objects with filename/file_url attributes
    elif hasattr(file_input, 'filename') and hasattr(file_input, 'file_url'):
        # Use filename to detect type
        if file_input.filename:
            file_path = Path(file_input.filename)
            extension = file_path.suffix.lower()
            mime_type, _ = mimetypes.guess_type(str(file_path))
        # Fallback to file_url if available
        elif file_input.file_url:
            return infer_file_type_from_url(file_input.file_url)
        else:
            return 'unknown'
    
    # Handle file objects
    elif hasattr(file_input, 'read'):
        if hasattr(file_input, 'name'):
            file_path = Path(file_input.name)
            extension = file_path.suffix.lower()
            mime_type, _ = mimetypes.guess_type(str(file_path))
        else:
            # For file objects without names, try to read a bit and guess
            # This is tricky, so we'll default to 'text' for now
            return 'text'
    
    # Handle URLs (including S3)
    elif isinstance(file_input, str) and is_s3_url(file_input):
        return infer_file_type_from_url(file_input)
    
    # Handle regular file paths
    else:
        file_path = Path(file_input)
        extension = file_path.suffix.lower()
        mime_type, _ = mimetypes.guess_type(str(file_path))
    
    # Detect based on extension and MIME type
    if extension in ['.txt', '.md', '.rst', '.log', '.csv', '.json', '.xml', '.yaml', '.yml', '.css']:
        return 'text'
    elif extension == '.pdf' or (mime_type and 'pdf' in mime_type):
        return 'pdf'
    elif extension == '.html' or (mime_type and 'html' in mime_type):
        return 'html'
    elif extension == '.docx' or (mime_type and 'wordprocessingml' in mime_type):
        return 'docx'
    elif extension == '.pptx' or (mime_type and 'presentationml' in mime_type):
        return 'pptx'
    elif extension == '.xlsx' or (mime_type and 'spreadsheetml' in mime_type):
        return 'xlsx'
    elif extension in ['.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.cxx', '.cc', '.h', '.hpp', 
                      '.cs', '.go', '.rs', '.rb', '.php', '.scala', '.kt', '.swift', '.r', '.m', '.mm', 
                      '.lua', '.pl', '.pm', '.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd',
                      '.clj', '.cljs', '.ex', '.exs', '.erl', '.hrl', '.hs', '.lhs', '.ml', '.mli',
                      '.fs', '.fsi', '.fsx', '.vb', '.pas', '.pp', '.inc', '.asm', '.s', '.sql',
                      '.elm', '.nim', '.cr', '.d', '.dart', '.groovy', '.jl', '.lisp', '.scm',
                      '.rkt', '.tcl', '.v', '.sv', '.svh', '.vhd', '.vhdl', '.cob', '.cbl', '.tex']:
        return 'code'
    elif mime_type and mime_type.startswith('text/'):
        return 'text'
    else:
        return 'unknown'


def extract_text_from_file(file_input: Union[str, Path, BinaryIO, TextIO, File]) -> tuple[str, dict]:
    """
    Extract text content from a file, URL, file object, or database model based on its type.
    
    Args:
        file_input: Path to file, URL, file object, or File dataclass object to extract content from
        
    Returns:
        Tuple of (content_string, metadata_dict)
        
    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If file type is not supported
        Exception: For other extraction errors
    """
    import os
    import tempfile

    # Handle different input types
    temp_file_path = None
    cleanup_temp = False
    
    try:
        # Handle File dataclass objects
        if isinstance(file_input, File):
            return _extract_from_db_model(file_input)
            
        # Handle database model objects (like SQLAlchemy models) or other objects with filename/file_url attributes
        elif hasattr(file_input, 'filename') and hasattr(file_input, 'file_url'):
            return _extract_from_db_model(file_input)
            
        # Handle file objects
        elif hasattr(file_input, 'read'):
            return _extract_from_file_object(file_input)
            
        # Handle URLs (including S3)
        elif isinstance(file_input, str) and is_s3_url(file_input):
            filename = get_filename_from_s3_url(file_input)
            extension = '.' + filename.split('.')[-1] if '.' in filename else '.pdf'
            return _extract_from_url_sync(file_input, extension)
            
        # Handle regular file paths
        else:
            file_path = Path(file_input)
            
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            file_type = detect_file_type(file_path)
            file_size = file_path.stat().st_size
            
            metadata = {
                'filename': file_path.name,
                'file_path': str(file_path),
                'file_type': file_type,
                'file_size': file_size,
                'source_type': 'local_file'
            }
            
            if file_type == 'text':
                return _extract_text_content(file_path), metadata
            elif file_type == 'code':
                return _extract_code_content(file_path), metadata
            elif file_type == 'pdf':
                return _extract_pdf_content(file_path), metadata
            elif file_type == 'html':
                return _extract_html_content(file_path), metadata
            elif file_type == 'docx':
                return _extract_docx_content(file_path), metadata
            elif file_type == 'pptx':
                return _extract_pptx_content(file_path), metadata
            elif file_type == 'xlsx':
                return _extract_xlsx_content(file_path), metadata
            else:
                # Fallback to text extraction for unknown file types
                return _extract_text_content(file_path), metadata
                
    except Exception as e:
        raise Exception(f"Error extracting content: {str(e)}")
    finally:
        # Clean up temporary files
        if cleanup_temp and temp_file_path and os.path.exists(temp_file_path):
            try:
                os.unlink(temp_file_path)
            except:
                pass


def _extract_from_db_model(db_model) -> tuple[str, dict]:
    """
    Extract content from a database model object or File dataclass.
    
    Args:
        db_model: Database model object or File dataclass with filename/documents_name and file_url/documents_path attributes
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    # Extract file info - handle both File dataclass and legacy database models
    if isinstance(db_model, File):
        filename = db_model.documents_name or 'unknown_file'
        file_url = db_model.documents_path
        file_size = 0  # Not available in File dataclass
        file_type_attr = 'unknown'
    else:
        filename = getattr(db_model, 'filename', 'unknown_file')
        file_url = getattr(db_model, 'file_url', None)
        file_size = getattr(db_model, 'file_size', 0)
        file_type_attr = getattr(db_model, 'file_type', 'unknown')
    
    # Additional metadata from the model
    base_metadata = {
        'filename': filename,
        'file_url': file_url,
        'file_size': file_size,
        'file_type_attr': file_type_attr,
        'source_type': 'file_dataclass' if isinstance(db_model, File) else 'database_model'
    }
    
    # Add extra model attributes if available
    if isinstance(db_model, File):
        # Handle File dataclass attributes
        for attr in ['collection_name', 'category', 'openai_models', 'company_api_keys']:
            value = getattr(db_model, attr, None)
            if value is not None:
                base_metadata[attr] = value
    else:
        # Handle legacy database model attributes
        for attr in ['id', 'company_id', 'user_id', 'upload_date', 'key', 'name_company']:
            if hasattr(db_model, attr):
                value = getattr(db_model, attr)
                # Convert datetime to string for JSON serialization
                if hasattr(value, 'isoformat'):
                    value = value.isoformat()
                base_metadata[attr] = value
    
    # Determine file type from filename
    file_type = detect_file_type(db_model)
    base_metadata['detected_file_type'] = file_type
    
    if not file_url:
        raise ValueError("Database model must have a file_url attribute")
    
    # Use the S3 URL to download and extract content
    if is_s3_url(file_url):
        try:
            # Download and extract using the existing URL extraction logic
            extension = '.' + filename.split('.')[-1] if '.' in filename else '.pdf'
            content, url_metadata = _extract_from_url_sync(file_url, extension)
            
            # Merge metadata from database model and URL extraction
            combined_metadata = {**base_metadata, **url_metadata}
            combined_metadata['source_type'] = 'database_model_s3'
            
            return content, combined_metadata
            
        except Exception as e:
            raise Exception(f"Error extracting content from database model S3 URL: {str(e)}")
    else:
        raise ValueError(f"Unsupported file URL format: {file_url}")


def _extract_from_file_object(file_obj: Union[BinaryIO, TextIO]) -> tuple[str, dict]:
    """
    Extract content from a file object by saving to temp file first.
    
    Args:
        file_obj: File object to extract content from
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    import os
    import tempfile

    # Determine file type and extension
    filename = getattr(file_obj, 'name', 'unknown_file')
    file_type = detect_file_type(file_obj)
    
    # Determine appropriate extension for temp file
    extension_map = {
        'text': '.txt',
        'pdf': '.pdf',
        'html': '.html',
        'docx': '.docx',
        'pptx': '.pptx',
        'xlsx': '.xlsx'
    }
    extension = extension_map.get(file_type, '.txt')
    
    # Create temporary file
    with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
        temp_path = temp_file.name
        
        # Copy content to temp file
        if hasattr(file_obj, 'mode') and 'b' in file_obj.mode:
            # Binary file object
            file_obj.seek(0)
            temp_file.write(file_obj.read())
        else:
            # Text file object
            file_obj.seek(0)
            content = file_obj.read()
            if isinstance(content, str):
                temp_file.write(content.encode('utf-8'))
            else:
                temp_file.write(content)
    
    try:
        # Process the temporary file
        temp_file_path = Path(temp_path)
        file_size = temp_file_path.stat().st_size
        
        metadata = {
            'filename': os.path.basename(filename),
            'file_path': filename,
            'file_type': file_type,
            'file_size': file_size,
            'source_type': 'file_object'
        }
        
        # Extract content based on type
        if file_type == 'text':
            content = _extract_text_content(temp_file_path)
        elif file_type == 'code':
            content = _extract_code_content(temp_file_path)
        elif file_type == 'pdf':
            content = _extract_pdf_content(temp_file_path)
        elif file_type == 'html':
            content = _extract_html_content(temp_file_path)
        elif file_type == 'docx':
            content = _extract_docx_content(temp_file_path)
        elif file_type == 'pptx':
            content = _extract_pptx_content(temp_file_path)
        elif file_type == 'xlsx':
            content = _extract_xlsx_content(temp_file_path)
        else:
            # Fallback to text extraction for unknown file types
            content = _extract_text_content(temp_file_path)
            
        return content, metadata
        
    finally:
        # Clean up temp file
        try:
            os.unlink(temp_path)
        except:
            pass


def _extract_from_url_sync(url: str, extension) -> tuple[str, dict]:
    """
    Extract content from URL by downloading first (synchronous version).
    
    Args:
        url: URL to download and extract content from
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    import os
    import tempfile

    import httpx

    # Download file content
    try:
        with httpx.Client() as client:
            response = client.get(url)
            response.raise_for_status()
            
            content_bytes = response.content
            content_type = response.headers.get('content-type', 'unknown')
            file_size = len(content_bytes)
    except Exception as e:
        raise Exception(f"Failed to download URL {url}: {str(e)}")
    
    # Create temporary file
    with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
        temp_path = temp_file.name
        temp_file.write(content_bytes)
    
    try:
        # Process the temporary file
        temp_file_path = Path(temp_path)
        
        metadata = {
            'file_path': url,
            'file_size': file_size,
            'content_type': content_type,
            'source_type': 'url'
        }
        
        # Extract content based on type
        if extension in ['.txt', '.md', '.rst', '.log', '.csv', '.json', '.xml', '.yaml', '.yml', '.css']:
            content = _extract_text_content(temp_file_path)
        elif extension in ['.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.cxx', '.cc', '.h', '.hpp', 
                          '.cs', '.go', '.rs', '.rb', '.php', '.scala', '.kt', '.swift', '.r', '.m', '.mm', 
                          '.lua', '.pl', '.pm', '.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd',
                          '.clj', '.cljs', '.ex', '.exs', '.erl', '.hrl', '.hs', '.lhs', '.ml', '.mli',
                          '.fs', '.fsi', '.fsx', '.vb', '.pas', '.pp', '.inc', '.asm', '.s', '.sql',
                          '.elm', '.nim', '.cr', '.d', '.dart', '.groovy', '.jl', '.lisp', '.scm',
                          '.rkt', '.tcl', '.v', '.sv', '.svh', '.vhd', '.vhdl', '.cob', '.cbl', '.tex']:
            content = _extract_code_content(temp_file_path)
        elif extension == '.pdf':
            content = _extract_pdf_content(temp_file_path)
        elif extension == '.html':
            content = _extract_html_content(temp_file_path)
        elif extension == '.docx':
            content = _extract_docx_content(temp_file_path)
        elif extension == '.pptx':
            content = _extract_pptx_content(temp_file_path)
        elif extension == '.xlsx':
            content = _extract_xlsx_content(temp_file_path)
        else:
            # Fallback to text extraction for unknown file types
            content = _extract_text_content(temp_file_path)
            
        return content, metadata
        
    finally:
        # Clean up temp file
        try:
            os.unlink(temp_path)
        except:
            pass


def _extract_code_content(file_path: Path) -> str:
    """
    Extract content from source code files using LangChain LanguageParser.
    
    Args:
        file_path: Path to source code file
        
    Returns:
        Structured code content as string
    """
    try:
        # Map file extensions to Language enum values supported by LanguageParser
        extension_to_language = {
            '.py': Language.PYTHON,
            '.js': Language.JS,
            '.ts': Language.TS,
            '.jsx': Language.JS,
            '.tsx': Language.TS,
            '.java': Language.JAVA,
            '.c': Language.C,
            '.cpp': Language.CPP,
            '.cxx': Language.CPP,
            '.cc': Language.CPP,
            '.h': Language.C,
            '.hpp': Language.CPP,
            '.cs': Language.CSHARP,
            '.go': Language.GO,
            '.rs': Language.RUST,
            '.rb': Language.RUBY,
            '.php': Language.PHP,
            '.scala': Language.SCALA,
            '.kt': Language.KOTLIN,
            '.lua': Language.LUA,
            '.pl': Language.PERL,
            '.pm': Language.PERL,
            '.html': Language.HTML,
            '.md': Language.MARKDOWN,
            '.sol': Language.SOL,
            '.ex': Language.ELIXIR,
            '.exs': Language.ELIXIR,
            '.hs': Language.HASKELL,
            '.lhs': Language.HASKELL,
            '.cob': Language.COBOL,
            '.cbl': Language.COBOL,
            '.ps1': Language.POWERSHELL,
            '.vb': Language.VISUALBASIC6,
            '.tex': Language.LATEX,
            '.rst': Language.RST,
            '.proto': Language.PROTO,
            '.swift': Language.SWIFT
        }
        
        # Get file extension and determine language
        extension = file_path.suffix.lower()
        language = extension_to_language.get(extension)
        
        # Create a temporary directory for the GenericLoader
        import tempfile
        import os
        import shutil
        
        with tempfile.TemporaryDirectory() as temp_dir:
            # Copy the file to temp directory to use with GenericLoader
            temp_file_path = os.path.join(temp_dir, file_path.name)
            shutil.copy2(file_path, temp_file_path)
            
            # Use GenericLoader with LanguageParser
            if language:
                parser = LanguageParser(language=language, parser_threshold=0)
            else:
                # If language not recognized, use without specifying language
                parser = LanguageParser(language=None, parser_threshold=0)
            
            loader = GenericLoader.from_filesystem(
                temp_dir,
                glob=file_path.name,
                parser=parser
            )
            
            documents = loader.load()
            
            # Combine all documents with metadata
            content_parts = []
            for doc in documents:
                # Add metadata about the document type (function, class, etc.)
                metadata = doc.metadata
                doc_type = metadata.get('content_type', 'code')
                source_info = metadata.get('source', '')
                
                if doc_type and doc_type != 'code':
                    content_parts.append(f"=== {doc_type.upper()}: {source_info} ===\n{doc.page_content}")
                else:
                    content_parts.append(doc.page_content)
            
            return "\n\n".join(content_parts) if content_parts else ""
            
    except Exception as e:
        # Fallback to simple text extraction if LanguageParser fails
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return f"=== Source Code File: {file_path.name} ===\n{content}"
        except UnicodeDecodeError:
            # Try other encodings
            encodings = ['latin1', 'cp1252', 'iso-8859-1']
            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                    return f"=== Source Code File: {file_path.name} ===\n{content}"
                except UnicodeDecodeError:
                    continue
            
            # If all encodings fail, use utf-8 with error handling
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            return f"=== Source Code File: {file_path.name} ===\n{content}"


def _extract_text_content(file_path: Path) -> str:
    """
    Extract content from text files using LangChain TextLoader.
    
    Args:
        file_path: Path to text file
        
    Returns:
        File content as string
    """
    try:
        loader = TextLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        # Fallback to manual encoding detection if LangChain fails
        encodings = ['utf-8', 'utf-8-sig', 'latin1', 'cp1252', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        
        # If all encodings fail, use utf-8 with error handling
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()


def _extract_pdf_content(file_path: Path) -> str:
    """
    Extract text content from PDF files using LangChain PDF loaders.
    
    Args:
        file_path: Path to PDF file
        
    Returns:
        Extracted text content
        
    Raises:
        Exception: For PDF processing errors
    """
    try:
        # Try PyPDFLoader first (requires pypdf)
        loader = PyPDFLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        try:
            # Fallback to UnstructuredPDFLoader
            loader = UnstructuredPDFLoader(str(file_path))
            documents = loader.load()
            return "\n\n".join([doc.page_content for doc in documents])
        except Exception as e2:
            # Final fallback to original PyPDF2 implementation
            try:
                import PyPDF2
            except ImportError:
                try:
                    import pypdf
                    PyPDF2 = pypdf
                except ImportError:
                    raise ImportError(
                        "PDF processing requires PyPDF2 or pypdf. Install with: pip install PyPDF2"
                    )
            
            try:
                with open(file_path, 'rb') as file:
                    pdf_reader = PyPDF2.PdfReader(file)
                    text_content = []
                    
                    for page_num, page in enumerate(pdf_reader.pages):
                        try:
                            page_text = page.extract_text()
                            if page_text.strip():
                                text_content.append(f"--- Page {page_num + 1} ---\n{page_text}")
                        except Exception as e:
                            # Skip problematic pages but continue with others
                            text_content.append(f"--- Page {page_num + 1} ---\n[Error extracting page: {str(e)}]")
                    
                    return "\n\n".join(text_content)
                    
            except Exception as e:
                raise Exception(f"Error processing PDF file: {str(e)}")


def _extract_html_content(file_path: Path) -> str:
    """
    Extract text content from HTML files using LangChain HTML loaders.
    
    Args:
        file_path: Path to HTML file
        
    Returns:
        Extracted text content
        
    Raises:
        Exception: For HTML processing errors
    """
    try:
        # Try UnstructuredHTMLLoader first
        loader = UnstructuredHTMLLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        try:
            # Fallback to BSHTMLLoader
            loader = BSHTMLLoader(str(file_path))
            documents = loader.load()
            return "\n\n".join([doc.page_content for doc in documents])
        except Exception as e2:
            raise Exception(f"Error processing HTML file: {str(e2)}")


def _extract_docx_content(file_path: Path) -> str:
    """
    Extract text content from DOCX files using LangChain Word loader.
    
    Args:
        file_path: Path to DOCX file
        
    Returns:
        Extracted text content
        
    Raises:
        Exception: For DOCX processing errors
    """
    try:
        loader = UnstructuredWordDocumentLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        raise Exception(f"Error processing DOCX file: {str(e)}")


def _extract_pptx_content(file_path: Path) -> str:
    """
    Extract text content from PPTX files using LangChain PowerPoint loader.
    
    Args:
        file_path: Path to PPTX file
        
    Returns:
        Extracted text content
        
    Raises:
        Exception: For PPTX processing errors
    """
    try:
        loader = UnstructuredPowerPointLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        raise Exception(f"Error processing PPTX file: {str(e)}")


def _extract_xlsx_content(file_path: Path) -> str:
    """
    Extract text content from XLSX files using LangChain Excel loader.
    
    Args:
        file_path: Path to XLSX file
        
    Returns:
        Extracted text content
        
    Raises:
        Exception: For XLSX processing errors
    """
    try:
        loader = UnstructuredExcelLoader(str(file_path))
        documents = loader.load()
        return "\n\n".join([doc.page_content for doc in documents])
    except Exception as e:
        raise Exception(f"Error processing XLSX file: {str(e)}")


async def extract_file_content_async(file_input: Union[str, Path, BinaryIO, TextIO, File]) -> tuple[str, dict]:
    """
    Asynchronously extract content from a file, URL, file object, or database model.
    
    Args:
        file_input: Path to file, URL, file object, or File dataclass object to extract content from
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    # Handle File dataclass objects
    if isinstance(file_input, File):
        file_url = file_input.documents_path
        if file_url and is_s3_url(file_url):
            # Use async extraction for File dataclass with S3 URL
            return await _extract_from_db_model_async(file_input)
        else:
            # Fallback to sync processing in thread pool
            import asyncio
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, extract_text_from_file, file_input)
    
    # Handle database model objects
    elif hasattr(file_input, 'filename') and hasattr(file_input, 'file_url'):
        file_url = getattr(file_input, 'file_url', None)
        if file_url and is_s3_url(file_url):
            # Use async extraction for database model with S3 URL
            return await _extract_from_db_model_async(file_input)
        else:
            # Fallback to sync processing in thread pool
            import asyncio
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, extract_text_from_file, file_input)
    
    # Handle URLs with proper async download
    elif isinstance(file_input, str) and is_s3_url(file_input):
        return await _extract_from_url_async(file_input)
    
    # For file objects and local files, run in thread pool
    else:
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, extract_text_from_file, file_input)


async def _extract_from_db_model_async(db_model) -> tuple[str, dict]:
    """
    Asynchronously extract content from a database model object or File dataclass.
    
    Args:
        db_model: Database model object or File dataclass with filename/documents_name and file_url/documents_path attributes
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    # Extract file info - handle both File dataclass and legacy database models
    if isinstance(db_model, File):
        filename = db_model.documents_name or 'unknown_file'
        file_url = db_model.documents_path
        file_size = 0  # Not available in File dataclass
        file_type_attr = 'unknown'
    else:
        filename = getattr(db_model, 'filename', 'unknown_file')
        file_url = getattr(db_model, 'file_url', None)
        file_size = getattr(db_model, 'file_size', 0)
        file_type_attr = getattr(db_model, 'file_type', 'unknown')
    
    # Additional metadata from the model
    base_metadata = {
        'filename': filename,
        'file_url': file_url,
        'file_size': file_size,
        'file_type_attr': file_type_attr,
        'source_type': 'file_dataclass_async' if isinstance(db_model, File) else 'database_model_async'
    }
    
    # Add extra model attributes if available
    if isinstance(db_model, File):
        # Handle File dataclass attributes
        for attr in ['collection_name', 'category', 'openai_models', 'company_api_keys']:
            value = getattr(db_model, attr, None)
            if value is not None:
                base_metadata[attr] = value
    else:
        # Handle legacy database model attributes
        for attr in ['id', 'company_id', 'user_id', 'upload_date', 'key', 'name_company']:
            if hasattr(db_model, attr):
                value = getattr(db_model, attr)
                # Convert datetime to string for JSON serialization
                if hasattr(value, 'isoformat'):
                    value = value.isoformat()
                base_metadata[attr] = value
    
    # Determine file type from filename
    file_type = detect_file_type(db_model)
    base_metadata['detected_file_type'] = file_type
    
    if not file_url:
        raise ValueError("Database model must have a file_url attribute")
    
    # Use the S3 URL to download and extract content asynchronously
    if is_s3_url(file_url):
        try:
            # Download and extract using the existing async URL extraction logic
            content, url_metadata = await _extract_from_url_async(file_url, extension= "." + filename.split(".")[-1])
            
            # Merge metadata from database model and URL extraction
            combined_metadata = {**base_metadata, **url_metadata}
            combined_metadata['source_type'] = 'database_model_s3_async'
            
            return content, combined_metadata
            
        except Exception as e:
            raise Exception(f"Error extracting content from database model S3 URL (async): {str(e)}")
    else:
        raise ValueError(f"Unsupported file URL format: {file_url}")


async def _extract_from_url_async(url: str, extension) -> tuple[str, dict]:
    """
    Extract content from URL by downloading first (asynchronous version).
    
    Args:
        url: URL to download and extract content from
        
    Returns:
        Tuple of (content_string, metadata_dict)
    """
    import os
    import tempfile

    import httpx

    # Download file content asynchronously
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url)
            response.raise_for_status()
            
            content_bytes = response.content
            content_type = response.headers.get('content-type', 'unknown')
            file_size = len(content_bytes)
    except Exception as e:
        raise Exception(f"Failed to download URL {url}: {str(e)}")
    
    # Create temporary file
    with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
        temp_path = temp_file.name
        temp_file.write(content_bytes)
    
    try:
        # Process the temporary file (run in thread pool since extraction is sync)
        import asyncio
        loop = asyncio.get_event_loop()
        
        def _process_temp_file():
            temp_file_path = Path(temp_path)
            
            metadata = {
                'file_path': url,
                'file_size': file_size,
                'content_type': content_type,
                'source_type': 'url'
            }
            
            # Extract content based on type
            if extension in ['.txt', '.md', '.rst', '.log', '.csv', '.json', '.xml', '.yaml', '.yml', '.css']:
                content = _extract_text_content(temp_file_path)
            elif extension in ['.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.cxx', '.cc', '.h', '.hpp', 
                              '.cs', '.go', '.rs', '.rb', '.php', '.scala', '.kt', '.swift', '.r', '.m', '.mm', 
                              '.lua', '.pl', '.pm', '.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd',
                              '.clj', '.cljs', '.ex', '.exs', '.erl', '.hrl', '.hs', '.lhs', '.ml', '.mli',
                              '.fs', '.fsi', '.fsx', '.vb', '.pas', '.pp', '.inc', '.asm', '.s', '.sql',
                              '.elm', '.nim', '.cr', '.d', '.dart', '.groovy', '.jl', '.lisp', '.scm',
                              '.rkt', '.tcl', '.v', '.sv', '.svh', '.vhd', '.vhdl', '.cob', '.cbl', '.tex']:
                content = _extract_code_content(temp_file_path)
            elif extension == '.pdf':
                content = _extract_pdf_content(temp_file_path)
            elif extension == '.html':
                content = _extract_html_content(temp_file_path)
            elif extension == '.docx':
                content = _extract_docx_content(temp_file_path)
            elif extension == '.pptx':
                content = _extract_pptx_content(temp_file_path)
            elif extension == '.xlsx':
                content = _extract_xlsx_content(temp_file_path)
            else:
                # Fallback to text extraction for unknown file types
                content = _extract_text_content(temp_file_path)
                
            return content, metadata
        
        return await loop.run_in_executor(None, _process_temp_file)
        
    finally:
        # Clean up temp file
        try:
            os.unlink(temp_path)
        except:
            pass


def get_supported_file_types() -> list[str]:
    """
    Get list of supported file types for indexing.
    
    Returns:
        List of supported file extensions
    """
    return [
        '.txt', '.md', '.rst', '.log', '.csv', '.json', '.xml', '.yaml', '.yml', '.css',  # Text files
        '.pdf',  # PDF files
        '.html',  # HTML files
        '.docx',  # Microsoft Word documents
        '.pptx',  # Microsoft PowerPoint presentations
        '.xlsx',  # Microsoft Excel spreadsheets
        # Source code files
        '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.cxx', '.cc', '.h', '.hpp', 
        '.cs', '.go', '.rs', '.rb', '.php', '.scala', '.kt', '.swift', '.r', '.m', '.mm', 
        '.lua', '.pl', '.pm', '.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd',
        '.clj', '.cljs', '.ex', '.exs', '.erl', '.hrl', '.hs', '.lhs', '.ml', '.mli',
        '.fs', '.fsi', '.fsx', '.vb', '.pas', '.pp', '.inc', '.asm', '.s', '.sql',
        '.elm', '.nim', '.cr', '.d', '.dart', '.groovy', '.jl', '.lisp', '.scm',
        '.rkt', '.tcl', '.v', '.sv', '.svh', '.vhd', '.vhdl', '.cob', '.cbl', '.tex'
    ]


def is_supported_file(file_input: Union[str, Path, BinaryIO, TextIO, File]) -> bool:
    """
    Check if a file type is supported for indexing.
    
    Args:
        file_input: Path to the file, URL, file object, or File dataclass object
        
    Returns:
        True if file type is supported, False otherwise
    """
    # Handle File dataclass objects
    if isinstance(file_input, File):
        # Use filename to check support
        if file_input.documents_name:
            file_path = Path(file_input.documents_name)
            return file_path.suffix.lower() in get_supported_file_types()
        # Fallback to file_url if available
        elif file_input.documents_path and is_s3_url(file_input.documents_path):
            file_type = infer_file_type_from_url(file_input.documents_path)
            return file_type != 'unknown'
        else:
            return False
    
    # Handle database model objects (like SQLAlchemy models) or other objects with filename/file_url attributes
    elif hasattr(file_input, 'documents_name') and hasattr(file_input, 'documents_path'):
        # Use filename to check support
        if file_input.documents_name:
            file_path = Path(file_input.documents_name)
            return file_path.suffix.lower() in get_supported_file_types()
        # Fallback to file_url if available
        elif file_input.documents_path and is_s3_url(file_input.documents_path):
            file_type = infer_file_type_from_url(file_input.documents_path)
            return file_type != 'unknown'
        else:
            return False
    
    # Handle file objects
    elif hasattr(file_input, 'read'):
        # Try to get filename from file object
        if hasattr(file_input, 'name'):
            file_path = Path(file_input.name)
            return file_path.suffix.lower() in get_supported_file_types()
        else:
            # If no filename, assume it's supported (we'll try to detect type later)
            return True
    
    # Handle URLs (including S3)
    elif isinstance(file_input, str) and is_s3_url(file_input):
        file_type = infer_file_type_from_url(file_input)
        return file_type != 'unknown'
    
    # Handle regular file paths
    else:
        file_path = Path(file_input)
        return file_path.suffix.lower() in get_supported_file_types()