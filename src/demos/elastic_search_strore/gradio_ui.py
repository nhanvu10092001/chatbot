# from dotenv import load_dotenv

# load_dotenv()
import gradio as gr
import requests
import os

HOST = os.getenv("FASTAPI_HOST")
PORT = os.getenv("FASTAPI_PORT")


def upload_files(file1, file2_list):
    # Kiểm tra tệp Excel
    if file1 is None or not file1.name.endswith(".xlsx"):
        return "Error: Please upload a valid Excel file."

    # Kiểm tra danh sách tệp thứ hai
    if not file2_list:
        return "Error: Please upload at least one PowerPoint or PDF file."

    files = []
    # Chuẩn bị tệp Excel
    files.append(
        (
            "data_file",
            (
                os.path.basename(file1.name),
                open(file1.name, "rb"),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        )
    )

    # Thêm từng tệp trong danh sách file2_list vào dữ liệu gửi đi
    for f in file2_list:
        # Xác định loại MIME dựa trên phần mở rộng của tệp
        if f.name.endswith(".pdf"):
            mime_type = "application/pdf"
        elif f.name.endswith(".pptx"):
            mime_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        else:
            mime_type = "application/octet-stream"  # Loại mặc định

        files.append(
            (
                "context_files",
                (
                    os.path.basename(f.name),
                    open(f.name, "rb"),
                    mime_type,
                ),
            )
        )

    try:
        # Gửi yêu cầu POST đến API
        response = requests.post(
            f"http://{HOST}:{PORT}/elastic_database_embedding", files=files
        )
        return f"Successfully uploaded files. Response: {response.json()}"
    except Exception as e:
        return "Error occurred: " + str(e)


if __name__ == "__main__":
    # Chạy ứng dụng Gradio
    gr.Interface(
        fn=upload_files,
        inputs=[
            gr.File(label="Excel File"),
            gr.File(label="PowerPoint or PDF Files", file_count="multiple"),
        ],
        outputs=gr.Textbox(label="Response from API"),
        title="Upload Files to API",
        description="Upload an Excel file and one or more PowerPoint or PDF files to the API.",
    ).launch(server_name="", server_port=7862)
# with gr.Blocks() as demo:
#     gr.Markdown("Upload Files to API")

#     file_input1 = gr.File(label="Excel File")
#     file_input2 = gr.File(label="Powerpoint File")
#     submit_button = gr.Button("Send Files")
#     output_text = gr.Textbox(label="Response from API")

#     submit_button.click(fn=upload_files, inputs=[file_input1, file_input2], outputs=output_text)

# demo.launch()
