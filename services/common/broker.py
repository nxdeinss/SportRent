import os
import json

import pika
import logging
import time

RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://guest:guest@localhost:5672/%2F"
)

EXCHANGE = "sportrent.events"


def create_connection():
    parameters = pika.URLParameters(RABBITMQ_URL)

    parameters.connection_attempts = 1
    parameters.socket_timeout = 5
    parameters.blocked_connection_timeout = 5

    return pika.BlockingConnection(parameters)


def declare_exchange(channel):
    channel.exchange_declare(
        exchange=EXCHANGE,
        exchange_type="topic",
        durable=True
    )


def publish_event(event_type: str, event: dict):
    connection = create_connection()

    try:
        channel = connection.channel()

        declare_topology(channel)

        channel.confirm_delivery()

        channel.basic_publish(
            exchange=EXCHANGE,
            routing_key=event_type,
            body=json.dumps(
                event,
                ensure_ascii=False
            ).encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json",
                content_encoding="utf-8",
                delivery_mode=2,
                message_id=event["eventId"],
                correlation_id=event["correlationId"]
            ),
            mandatory=True
        )

    finally:
        if connection.is_open:
            connection.close()

def declare_topology(channel):

    declare_exchange(channel)

    queues = {
        "rental.payment-events": [
            "payment.completed",
            "payment.failed"
        ],
        "notification.rental-events": [
            "rental.confirmed",
            "rental.cancelled",
            "rental.completed"
        ]
    }

    for queue_name, routing_keys in queues.items():

        channel.queue_declare(
            queue=queue_name,
            durable=True
        )

        for routing_key in routing_keys:

            channel.queue_bind(
                exchange=EXCHANGE,
                queue=queue_name,
                routing_key=routing_key
            )

logger = logging.getLogger("rabbitmq")


def consume_events(
    queue_name,
    routing_keys,
    handler,
    stop_event
):
    while not stop_event.is_set():

        connection = None

        try:
            connection = create_connection()

            channel = connection.channel()

            declare_exchange(channel)

            channel.queue_declare(
                queue=queue_name,
                durable=True
            )

            for routing_key in routing_keys:

                channel.queue_bind(
                    exchange=EXCHANGE,
                    queue=queue_name,
                    routing_key=routing_key
                )

            channel.basic_qos(
                prefetch_count=1
            )

            logger.info(
                "Listening to queue: %s",
                queue_name
            )

            while not stop_event.is_set():

                method, properties, body = (
                    channel.basic_get(
                        queue=queue_name,
                        auto_ack=False
                    )
                )

                if method is None:
                    connection.process_data_events(
                        time_limit=1
                    )
                    continue

                try:
                    event = json.loads(
                        body.decode("utf-8")
                    )

                    handler(event)

                    channel.basic_ack(
                        delivery_tag=method.delivery_tag
                    )

                except Exception as exc:

                    logger.warning(
                        "Event processing failed: %s",
                        exc
                    )

                    channel.basic_nack(
                        delivery_tag=method.delivery_tag,
                        requeue=True
                    )

                    stop_event.wait(2)

        except Exception as exc:

            logger.warning(
                "RabbitMQ connection failed: %s",
                exc
            )

        finally:
            if connection is not None:
                if connection.is_open:
                    connection.close()

        stop_event.wait(2)