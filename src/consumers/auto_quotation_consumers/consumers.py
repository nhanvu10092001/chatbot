import json
import os
import traceback
import requests
# from dotenv import load_dotenv

# load_dotenv()
from kafka import KafkaConsumer
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres.shallow import AsyncShallowPostgresSaver
from langgraph.prebuilt import create_react_agent
from mq import AbstractConsumer
from const import (
    BOOTSTRAP_SERVERS,
    AUTO_QUOTATION_CONSUMER_QUEUE,
    MCP_SEVER_URL,
    DATA_BASE_URL,
)
from logs import logger


class AutoQuotationConsumer(AbstractConsumer):
    def __init__(self, bootstrap_servers, queue_name):
        self.bootstrap_servers = bootstrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=bootstrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="my-consumer-group",
        )

    async def start(self, **kwargs):
        """
        Starts the consumer and processes messages from the Kafka topic.

        Args:
            **kwargs: Additional keyword arguments to be passed to the process method.

        Returns:
            None

        Raises:
            Exception: If an error occurs during processing.

        Notes:
            This method is abstract and must be implemented by subclasses.

        """
        try:
            for message in self.consumer:
                try:
                    print("Receive a message from Kafka:", message)
                    await self._process(message, **kwargs)
                    print("Done processing message")
                except Exception as e:
                    print(f"Consumer error: {traceback.format_exc()}")
                finally:
                    self.consumer.commit()
        finally:
            self.consumer.close()

    @classmethod
    async def create(cls, bootstrap_servers, queue_name):
        self = cls(bootstrap_servers, queue_name)
        await self.init_consumer()
        return self

    async def init_consumer(self):
        try:
            client = MultiServerMCPClient(
                {
                    "create_estimation_file": {
                        "url": MCP_SEVER_URL,
                        "transport": "sse",
                    }
                }
            )
            logger.info(f"Connected to MCP server at {MCP_SEVER_URL}")
            tools = await client.get_tools()
            logger.info(f"Got tools from MCP server: {tools}")
        except Exception as E:
            logger.error(f"Error when get tools from MCP sever at {MCP_SEVER_URL} with error: {E}")
            tools=[]
        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
        self.checkpointer = AsyncShallowPostgresSaver.from_conn_string(DATA_BASE_URL)
        self.memory = await self.checkpointer.__aenter__()
        await self.memory.setup()

        self.agent = create_react_agent(
            model=llm,
            tools=tools,
            prompt="""Your name is BobyBeull. You work for an IT company, where your main role is Assistance Engineer.
            Your task is answering questions and providing information about the company's services, products, and policies. You are also responsible for creating estimation files based on user requests.
            You will receive a request to create an estimation file. The request will contain the necessary information to generate the file, such as the type of service, product details, and any specific requirements from the user. Your job is to process this request and create an estimation file in Excel format. After creating the file, provide the URL to the user and instruct them to access it via the /get_estimation_file API: :8001/get_estimation_file?url=<url>.""",
            checkpointer=self.memory,
        )

    async def _process(self, message, **kwargs):
        data = json.loads(message.value.decode("utf-8"))
        webhook = data.get("webhook_url", None)
        input_message = data["message"]
        config = data["config"]
        request_id = data["request_id"]
        logger.info(f"Config {config} Received message with request_id: {request_id}")
        try:
            # Get LLM result
            logger.info(f"Input message: {input_message}")
            llm_response = await self.agent.ainvoke(
                input={"messages": input_message}, config=config
            )
            logger.info(f"LLM response: {llm_response}")
            response = requests.post(
                webhook,
                json={
                    "request_id": request_id,
                    "result": llm_response["messages"][-1].content,
                },
            )
            logger.info(f"Sent response to webhook with ID: {request_id}")
        except Exception as e:
            logger.error(f"Error processing message: {e}")


async def main():
    logger.info("Consumer starting...")
    consumer = await AutoQuotationConsumer.create(
        BOOTSTRAP_SERVERS, AUTO_QUOTATION_CONSUMER_QUEUE
    )
    await consumer.start()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
