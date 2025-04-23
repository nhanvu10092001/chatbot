from pydantic import BaseModel

SPACING = " - "
DEFAULT_CONNECT_KEY = ".*."

LANGUAGE = {"English": "en", "Japanese": "ja"}


class ReceiptIn4(BaseModel):
    MerchantName: str = ""
    MerchantPhoneNumber: str = ""
    MerchantAddress: str = ""
    Total: str = ""
    TransactionDate: str = ""


class InvoiceIn4(BaseModel):
    VendorName: str = ""
    VendorAddress: str = ""
    CustomerName: str = ""
    CustomerId: str = ""
    InvoiceDate: str = ""
    InvoiceId: str = ""
    InvoiceTotal: str = ""


class ImageIn4(BaseModel):
    image_link: str = ""
    image: str = ""

class ResponseDemoReceipt(BaseModel):
    message: str
    code: int
    result: list


class OcrInput(BaseModel):
    image_link: str
    language: str = "Japanese"


class OcrOutput(BaseModel):
    Supplier_name: str = ""
    Supplier_address: str = ""
    Date: str = ""
    Cost: str = ""


class ResponseMessage(BaseModel):
    code: int
    message: str
    result: list

class DL_OCR_Input(BaseModel):
    image_link: str
    
class ResponseOCR(BaseModel):
    date_expired: str = None
    