from datetime import datetime, timezone
from uuid import uuid4

from services.notification import repository
from services.notification.main import handle_rental_event


repository.initialize_database()

rental_id = str(uuid4())

event = {
    "eventId": str(uuid4()),
    "eventType": "rental.confirmed",
    "schemaVersion": 1,
    "occurredAt": datetime.now(
        timezone.utc
    ).isoformat(),
    "correlationId": rental_id,
    "payload": {
        "rentalId": rental_id,
        "customer": "client-1",
        "equipmentId": 1,
        "status": "CONFIRMED"
    }
}


print("First event processing:")

handle_rental_event(event)


print("Repeated event processing:")

handle_rental_event(event)


print("Notifications:")

result = repository.list_notifications(1, 20)

print(result)