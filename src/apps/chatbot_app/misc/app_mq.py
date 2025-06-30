import os

from mq.mq_factory_creator import create_factory

factory = create_factory(os.getenv('MQ_TYPE'))
