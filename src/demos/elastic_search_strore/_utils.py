from models.structure import FunctionGroupEST

def flatten_quotation_response(quotation: FunctionGroupEST, level: int = 0):
    """
    Flattens a nested QuotationResponse object into a list of rows for easier processing.

    Args:
        quotation (QuotationResponse): The quotation response object to flatten.
        level (int, optional): The current level of nesting. Defaults to 0.

    Returns:
        List[List[Optional[Union[str, int]]]]: A list of rows, where each row is a list of values representing
        different attributes of the quotation response at various levels of nesting.

    Raises:
        ValueError: If the level is not 0, 1, or 2.
    """
    rows = []

    func_name = quotation.name
    desc = quotation.desc
    ui = quotation.ui_effort
    api = quotation.api_effort

    if level == 0:  # Function Group
        row = [
            None,
            func_name,
            None,
            None,
            None,
            None,
            None,
            desc,
            None,
            None,
            None,
            None,
            None,
        ]
    elif level == 1:  # Function
        row = [
            None,
            None,
            None,
            func_name,
            None,
            None,
            None,
            desc,
            None,
            None,
            None,
            None,
            None,
        ]
    elif level == 2:  # Sub Function
        row = [
            None,
            None,
            None,
            None,
            None,
            func_name,
            None,
            desc,
            None,
            None,
            None,
            None,
            None,
        ]
    else:
        raise ValueError("Invalid level")
    rows.append(row)

    if len(quotation.sub_functions) == 0:
        row[11] = ui
        row[12] = api
    else:
        for sub in quotation.sub_functions:
            rows.extend(flatten_quotation_response(sub, level=level + 1))

    return rows
