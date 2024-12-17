from .api_models import *
import numpy as np
import traceback
import re

def get_image_class_name(probs):
    """
    The function `get_image_class_name` returns "invoice" if the input probability is 0, otherwise it
    returns "receipt".

    :param probs: It seems like the `probs` parameter is used to determine the class name of an image.
    If the `probs` parameter is equal to 0, the function will return "invoice" as the class name.
    Otherwise, it will return "receipt" as the class name
    :return: The function `get_image_class_name` returns a string value. If the input `probs` is equal
    to 0, it returns "invoice", otherwise it returns "receipt".
    """
    if probs == 0:
        return "invoice"
    else:
        return "receipt"


def make_ocr(client, cls, image_bytes):
    """
    The `make_ocr` function utilizes Azure Cognitive Services to analyze a document image and classify
    it based on a specified prebuilt class.

    :param client: The `client` parameter in the `make_ocr` function is typically an instance of a
    service client class that allows you to interact with Azure Cognitive Services (Document Intelligence).
    :param cls: The `cls` parameter in the `make_ocr` function specifies the prebuilt model to be
    used for document analysis (e.g., 'receipt', 'invoice').
    :param image_bytes: The `image_bytes` parameter is expected to be a byte array representing
    the image data of the document to analyze.
    :return: The function `make_ocr` returns the result of the document analysis performed by
    the Azure Cognitive Services client on the provided image byte data.
    """
    # Start the document analysis using image bytes
    poller = client.begin_analyze_document(
        model_id=f"prebuilt-{cls}",  # prebuilt model type (receipt, invoice, etc.)
        document=image_bytes  # Image byte array as input
    )

    # Await the result from the poller
    in4 = poller.result()

    return in4

def make_ocr_url(client, cls, image_url):
    """
    The `make_ocr` function utilizes Azure Cognitive Services to analyze a document image and classify
    it based on a specified prebuilt class.

    :param client: The `client` parameter in the `make_ocr` function is typically an instance of a
    service client class that allows you to interact with Azure Cognitive Services (Document Intelligence).
    :param cls: The `cls` parameter in the `make_ocr` function specifies the prebuilt model to be
    used for document analysis (e.g., 'receipt', 'invoice').
    :param image_bytes: The `image_bytes` parameter is expected to be a byte array representing
    the image data of the document to analyze.
    :return: The function `make_ocr` returns the result of the document analysis performed by
    the Azure Cognitive Services client on the provided image byte data.
    """
    # Start the document analysis using image bytes
    poller = client.begin_analyze_document_from_url(
        model_id=f"prebuilt-{cls}",  # prebuilt model type (receipt, invoice, etc.)
        document_url=image_url  # Image byte array as input
    )

    # Await the result from the poller
    in4 = poller.result()

    return in4


def mapping_key(df, key, language, sub_key=""):
    """
    The function `mapping_keys` takes a DataFrame, a key, and a language as input, and returns the
    corresponding value for the key in the specified language if found, otherwise returns the key
    itself.

    :param df: A DataFrame containing data with keys and their translations in different languages
    :param key: The `key` parameter in the `mapping_keys` function is used to specify the key name that
    you want to look up in the DataFrame `df`. This key is used to filter the rows in the DataFrame and
    retrieve the corresponding value in the specified `language` column. If the key is found
    :param language: The `language` parameter in the `mapping_keys` function is used to specify the
    language of the key you want to retrieve from the DataFrame `df`. The function filters the rows in
    the DataFrame based on the provided `key` and then retrieves the corresponding value in the
    specified `language` column
    :param sub_key: A string to find multi level key. default is ""
    :return: The function `mapping_keys` takes a DataFrame `df`, a key value `key`, and a language
    parameter. It filters the DataFrame based on the key value, retrieves the corresponding value in the
    specified language column, and returns that value if it is a string, integer, or float. If the value
    is a string, it returns the string. If the value is not NaN, it returns the
    """

    try:
        if sub_key != "":
            query_key = sub_key + DEFAULT_CONNECT_KEY + key
        else:
            query_key = key
        filtered_rows = df[df["Key name"] == query_key]
        if not filtered_rows.empty:
            new_key = filtered_rows.iloc[0][language]
            if isinstance(new_key, (str, int, float)):
                if type(new_key) == str:
                    return new_key
                elif not np.isnan(new_key):
                    return new_key
                else:
                    return key
        else:
            return key
    except Exception as E:
        traceback.print_exc()
        return key


def get_in4_from_fields(fields: dict, language, mapping_df) -> dict:
    """
    This function takes in a dictionary of fields, a language, and a mapping DataFrame, and returns a
    list of dictionaries containing titles and values based on the fields and mapping information.

    :param fields: The `fields` parameter is a dictionary containing information about different fields.
    Each key in the dictionary represents a field, and the value associated with the key contains
    information about that field, such as its value type and content
    :type fields: dict
    :param language: The `language` parameter in the `get_in4_from_fields` function is used to specify
    the language in which the mapping should be done. It is passed as an argument to the function to
    determine the language context for mapping keys
    :param mapping_df: Mapping_df is a DataFrame that contains the mapping between field names and their
    corresponding labels in different languages. It is used to retrieve the appropriate label for a
    field based on the specified language
    :return: A dictionary containing the titles and values of the fields extracted from the input
    dictionary based on the specified conditions and mappings.
    """

    response = []
    for field in fields.keys():
        if fields.get(field).value_type == "list":  # get multiple field
            items = fields.get(field).value
            if items[0].value_type == "string":
                all_content = [string_process(item.content) for item in items]
                response.append(
                    {
                        "title": (
                            mapping_key(mapping_df, field, language)
                            if mapping_df.empty == False
                            else field
                        ),  # if have mapping -> find mapping else key = field
                        "value": SPACING.join(all_content),
                    }
                )
            else:
                all_key = list(items[0].value.keys())
                for pos in range(0, len(all_key)):
                    all_key[pos] = mapping_key(
                        mapping_df, all_key[pos], language, sub_key=field
                    )
                all_item = " - ".join(all_key)  # get columns of table
                all_item += "\n"
                for item in items:  # loop and get value
                    for in4 in item.value.keys():
                        if item.value.get(in4).content:
                            all_item += string_process(item.value.get(in4).content)
                            all_item += SPACING
                        else:
                            continue
                    all_item = all_item[: -len(SPACING)]
                    all_item += "\n"
                response.append(
                    {
                        "title": (
                            mapping_key(mapping_df, field, language)
                            if mapping_df.empty == False
                            else field
                        ),  # if have mapping -> find mapping else key = field
                        "value": all_item,
                    }
                )
        elif fields.get(field).content:  # check value is not None
            response.append(
                {
                    "title": (
                        mapping_key(mapping_df, field, language)
                        if mapping_df.empty == False
                        else field
                    ),  # if have mapping -> find mapping else key = field
                    "value": string_process(fields.get(field).content),
                }
            )
        else:
            continue
    return response


def extract_infomation(fields: dict, language, mapping_df) -> dict:
    """
    The function `extract_information` processes a dictionary of fields, extracting information based on
    the data type and mapping it using a mapping DataFrame and language.
    
    :param fields: The `fields` parameter is a dictionary containing information about the fields to
    extract. Each key in the dictionary represents a field, and the value associated with each key is an
    object that contains information about the field, such as its value and value type
    :type fields: dict
    :param language: The `extract_information` function you provided seems to be extracting information
    from a dictionary based on certain fields and mapping it using a mapping DataFram
    :param mapping_df: Mapping_df is a DataFrame that contains mapping information for keys in the
    fields dictionary. It is used to map keys to their corresponding values in a specific language
    :return: A list of dictionaries containing extracted information from the provided fields
    dictionary, based on the specified language and mapping DataFrame. The extracted information
    includes titles and processed values for each field key. If a field value is a list, the function
    iterates through each item in the list to extract information.
    """
    response = []
    for key in fields.keys():
        if fields.get(key).value_type == "list":  # case the field has many subfields
            items = fields.get(key).value
            for item in items:  # loop and get value per item in list Items
                obj_item = []
                for in4 in item.value.keys():
                    obj_item.append(
                        {
                            "title": (
                                mapping_key(mapping_df, in4, language, sub_key=key)
                                if mapping_df.empty == False
                                else in4
                            ),
                            "value": string_process(item.value.get(in4).content),
                        }
                    )
                response.append(obj_item)
        else:
            response.append(
                [
                    {
                        "title": (
                            mapping_key(mapping_df, key, language)
                            if mapping_df.empty == False
                            else key
                        ),
                        "value": string_process(fields.get(key).content),
                    }
                ]
            )
    return response


def string_process(string: str):
    """
    The function `string_process` takes a string as input and replaces any newline characters with
    spaces.
    
    :param string: Thank you for providing the code snippet. It looks like the function `string_process`
    takes a string as input and replaces any newline characters (`\n`) with a space
    :type string: str
    :return: The function `string_process` takes a string as input, replaces any newline characters with
    a space, and returns the modified string.
    """
    res = string.replace("\n", " ")
    # res = re.sub(r'[^\w\s./\$-:]', '', res)
    res = re.sub(r'[{}[\];\'"()_+=*&^%#@!?<>|\\]', '', res)
    return res
