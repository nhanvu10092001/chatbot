import argparse
from kafka.admin import KafkaAdminClient, NewTopic


def create_topic(
    topic_name,
    num_partitions=1,
    replication_factor=1,
    brokers="localhost:29092",
):
    # Create an Admin client
    admin_client = KafkaAdminClient(
        bootstrap_servers=brokers,
    )

    # Define the new topic
    topic = NewTopic(
        name=topic_name,
        num_partitions=num_partitions,
        replication_factor=replication_factor,
    )

    try:
        # Create the topic
        admin_client.create_topics([topic])
        print(
            f"Topic '{topic_name}' created successfully with {num_partitions} partitions and a replication factor of {replication_factor}."
        )
    except Exception as e:
        print(f"Failed to create topic '{topic_name}': {e}")
    finally:
        admin_client.close()


def main():
    # Set up argument parsing
    parser = argparse.ArgumentParser(description="Create a Kafka topic.")

    # Required argument
    parser.add_argument(
        "--topic_name", type=str, required=True, help="The name of the topic to create."
    )

    # Optional arguments
    parser.add_argument(
        "--num_partitions",
        type=int,
        default=1,
        help="Number of partitions (default: 1).",
    )
    parser.add_argument(
        "--replication_factor",
        type=int,
        default=1,
        help="Replication factor (default: 1).",
    )
    parser.add_argument(
        "--brokers",
        type=str,
        default="localhost:29092",
        help="Kafka broker address (default: localhost:29092).",
    )

    # Parse the arguments
    args = parser.parse_args()

    # Call the function with parsed arguments
    create_topic(
        args.topic_name,
        args.num_partitions,
        args.replication_factor,
        args.brokers,
    )


if __name__ == "__main__":
    main()
