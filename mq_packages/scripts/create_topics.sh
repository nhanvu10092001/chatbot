#!/bin/bash

# Function to run the create-topic command
create_topic() {
    topic_name=$1
    num_partitions=$2
    replication_factor=$3

    # Run the create-topic command
    create-topic --topic_name "$topic_name" --num_partitions "$num_partitions" --replication_factor "$replication_factor"

    # Check if the command was successful
    if [ $? -eq 0 ]; then
        echo "Successfully created topic '$topic_name'"
    else
        echo "Failed to create topic '$topic_name'"
        exit 1  # Exit the script on failure
    fi
}

# Create topics
create_topic "img_blur" 1 1
create_topic "img_upload" 1 1
create_topic "img_re_inv_ocr" 1 1
create_topic "img_dl_ocr" 1 1
create_topic "rcm_movie" 1 1
create_topic "hybrid_ocr" 1 1
create_topic "section_kie" 1 1
create_topic "ocr_only" 1 1
