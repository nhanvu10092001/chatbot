from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .langchain_openai_agent import LangChainOpenAIAgent
import os
from dotenv import load_dotenv
load_dotenv("/home/vupcln//consumers/auto_quotation_consumers/.env")
app = FastAPI()

# Define a Pydantic model for the input message
class InputMessage(BaseModel):
    message: str

# Create an instance of the LangChainOpenAIAgent
try:
    agent = LangChainOpenAIAgent(model="gpt-3.5-turbo")
except Exception as e:
    print(f"Error initializing LangChainOpenAIAgent: {e}")
    agent = None

# Define the API endpoint
@app.post("/chat")
async def process_message(input_message: InputMessage):
    if agent is None:
        raise HTTPException(status_code=500, detail="LangChainOpenAIAgent failed to initialize")
    try:
        output_message = agent(input_message.message)
        return {"output_message": output_message}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8800)
