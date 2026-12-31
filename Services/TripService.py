from fastapi import HTTPException
from datetime import datetime,timezone
from uuid import UUID
from sqlalchemy.orm import Session
from Models import Trip,User,TripRequest, RequestStatus,TripStatus, ChatRoom,ChatMessage, ChatParticipant
from Schemas.TripSchemas import AddRequest,TripResponse,NearbyTripResponse,RequestTrip
from Core.GeoUtils import calculate_distance
from fastapi import BackgroundTasks
from Services.EmailService import send_trip_request_email

class TripService:

    @staticmethod
    def addtrip(db:Session,current_user:User,trip_details:AddRequest)->TripResponse:

        #naive timezone
        trip_datetime = datetime.combine(
        trip_details.travel_date,
        trip_details.travel_time
        )

        #datetime.now is aware timezone
        if trip_datetime <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=400,
                detail="Trip must be scheduled in the future"
            )

        if trip_details.pickup_location.lower() == trip_details.destination.lower():
            raise HTTPException(
                status_code=400,
                detail="Pickup and destination cannot be the same"
            )
        add_details=Trip(user_id=current_user.user_id,pickup_location=trip_details.pickup_location,destination=trip_details.destination,
                        travel_date=trip_details.travel_date,travel_time=trip_details.travel_time,
                        available_seats=trip_details.available_seats,expected_total_cost=trip_details.expected_total_cost,
                        comment=trip_details.comment,pickup_latitude=trip_details.pickup_latitude,pickup_longitude=trip_details.pickup_longitude,
                        destination_latitude=trip_details.destination_latitude,destination_longitude=trip_details.destination_longitude)
        try :
            db.add(add_details)
            db.commit()
            db.refresh(add_details)
        
        except Exception:
            db.rollback()
            raise
    # When db.commit() fails, SQLAlchemy raises an exception. Before letting that exception continue, 
    # we call db.rollback() to clean up the failed transaction and return the session to a usable state. 
    # After that, we use raise to re-raise the same exception that originally occurred so that FastAPI 
    # can handle it normally and return an appropriate error response.
        return add_details

    # The configuration model_config = ConfigDict(from_attributes=True) tells 
    # Pydantic that the data source is an object with attributes, such as a SQLAlchemy model instance, 
    # rather than a dictionary. This allows FastAPI to read values like 
    # add_details.trip_id, add_details.pickup_location, and add_details.destination directly from 
    # the SQLAlchemy object and automatically map them to the corresponding fields in the response model. 
    # As a result, instead of manually creating and returning a TripResponse object by assigning every 
    # field one by one, we can simply write return add_details, making the code cleaner and easier to maintain 
    # while still ensuring that only the fields defined in the response model are returned to the frontend.

    @staticmethod
    def get_my_trip(db:Session,current_user:User)-> Trip:
        trips = (db.query(Trip).filter(Trip.user_id == current_user.user_id).all())

        return trips

    @staticmethod
    def get_trip_by_id(db: Session,current_user: User,trip_id: UUID) -> Trip:

        trip = (db.query(Trip).filter(Trip.trip_id == trip_id).first())

        if trip.user_id != current_user.user_id:  
            raise HTTPException(status_code=403,detail="Access denied")
        
        if not trip:
            raise HTTPException(status_code=404,detail="Trip not found")

        return trip

    @staticmethod
    def update_trip(db: Session,current_user: User,trip_id: UUID,trip_details: AddRequest) -> Trip:

        trip = (db.query(Trip).filter(Trip.trip_id == trip_id).first())

        if not trip:
                    raise HTTPException(status_code=404,detail="Trip not found")

        if trip.user_id != current_user.user_id:
            raise HTTPException(status_code=403,detail="Access denied")
        

        trip.pickup_location = trip_details.pickup_location
        trip.destination = trip_details.destination
        trip.travel_date = trip_details.travel_date
        trip.travel_time = trip_details.travel_time
        trip.available_seats = trip_details.available_seats
        trip.expected_total_cost = trip_details.expected_total_cost
        trip.comment = trip_details.comment
        trip.pickup_latitude=trip_details.pickup_latitude
        trip.pickup_longitude=trip_details.pickup_longitude,
        trip.destination_latitude=trip_details.destination_latitude
        trip.destination_longitude=trip_details.destination_longitude

        db.commit()
        db.refresh(trip)

        return trip

    @staticmethod
    def delete_trip(db: Session,current_user: User,trip_id: UUID):

        trip = (db.query(Trip).filter(Trip.trip_id == trip_id).first())

        if trip.user_id != current_user.user_id:
            raise HTTPException(status_code=403,detail="Access denied")
        
        if not trip:
            raise HTTPException(status_code=404,detail="Trip not found")

        trip.status = TripStatus.CANCELLED.value
        db.commit()

        return {
            "message": "Trip cancelled successfully"
        }

    @staticmethod
    def nearby_trips(latitude: float,longitude: float,radius: float,db:Session,current_user: User):
         """1. Get all eligible trips
            2. Ignore trips created by current user
            3. Calculate distance
            4. Return only trips within radius"""
         
         trips = (
            db.query(Trip, User.username, TripRequest.status)
            .join(
                User,
                User.user_id == Trip.user_id
            )
            .outerjoin(
                TripRequest,
                (TripRequest.trip_id == Trip.trip_id) &
                (TripRequest.requester_id == current_user.user_id)
            )
            .filter(
                Trip.user_id != current_user.user_id,
                Trip.status == TripStatus.OPEN.value
            )
            .all()
         )
         nearby_trips = []
        
         for item , username , request_status in trips:

            distance = calculate_distance(latitude,longitude,item.pickup_latitude,item.pickup_longitude)

            if distance <= radius:

                trip_response = TripResponse.model_validate(item)

                nearby_trips.append(NearbyTripResponse(**trip_response.model_dump(),username=username,distance=round(distance, 2),request_status=request_status))

         nearby_trips.sort(key=lambda x: x.distance)

         return nearby_trips

    @staticmethod
    def request_trip(db: Session,current_user: User,trip_id: UUID,trip_request:RequestTrip):

        trip = db.query(Trip).filter(Trip.trip_id == trip_id).first()

        if not trip:
            raise HTTPException(status_code=404,detail="Trip not found")
        
        if trip.user_id == current_user.user_id:
            raise HTTPException(status_code=400,detail="Cannot join your own trip")

        if trip.status == TripStatus.CANCELLED.value:
                    raise HTTPException(status_code=400,detail="Trip is not available for requests")
        
        existing_request = db.query(TripRequest).filter(TripRequest.trip_id == trip_id,TripRequest.requester_id == current_user.user_id).first()
          
        if existing_request:
            if existing_request.status in [RequestStatus.PENDING.value,RequestStatus.APPROVED.value]:
                raise HTTPException(status_code=400,detail="Request already sent")
            
            if existing_request.status == RequestStatus.REJECTED.value:
                existing_request.status = RequestStatus.PENDING.value
                existing_request.requester_latitude = trip_request.requester_latitude
                existing_request.requester_longitude = trip_request.requester_longitude

            db.commit()

            return {
                "message": "Trip request sent",
                "request_status": existing_request.status
            }                    

        request = TripRequest(trip_id=trip_id,requester_id=current_user.user_id,requester_latitude=trip_request.requester_latitude,requester_longitude=trip_request.requester_longitude)
        
        db.add(request)
        db.commit()
        db.refresh(request)

        return {
                  "message": "Trip request sent",
                  "request_status": request.status
                }
        
    @staticmethod
    def get_trip_requests(db: Session,current_user: User,trip_request:RequestTrip):


        requests = db.query(TripRequest,User.username,Trip).join(Trip,Trip.trip_id == TripRequest.trip_id).join(User,User.user_id == TripRequest.requester_id).filter(Trip.user_id == current_user.user_id,TripRequest.status != RequestStatus.REJECTED.value).all()

        result = []

        for request, username, trip in requests:

            distance = None

            if (request.requester_latitude is not None and request.requester_longitude is not None):

                distance = round(calculate_distance(request.requester_latitude,request.requester_longitude,trip.pickup_latitude,trip.pickup_longitude),2)

            result.append(
                {
                    "request_id": request.request_id,
                    "trip_id": trip.trip_id,
                    "requester_name": username,
                    "pickup_location": trip.pickup_location,
                    "destination": trip.destination,
                    "distance": distance,
                    "status": request.status
                }
            )

        return result

    @staticmethod
    def approve_request(db: Session,current_user: User,request_id: UUID,background_tasks: BackgroundTasks):

        request = db.query(TripRequest).filter(TripRequest.request_id == request_id).first()

        if not request:
            raise HTTPException(status_code=404,detail="Request not found")

        requester = db.query(User).filter(User.user_id == request.requester_id).first()
        
        if not requester:
            raise HTTPException(status_code=404,detail="Requester not found")

        trip = db.query(Trip).filter(Trip.trip_id == request.trip_id).first()

        if not trip:
            raise HTTPException(status_code=404,detail="Trip not found")
        
        if trip.user_id != current_user.user_id:
                    raise HTTPException(status_code=403,detail="Access denied")

        if trip.status != TripStatus.OPEN.value:
            raise HTTPException(status_code=400,detail="Trip is not accepting requests")

        if trip.available_seats <= 0:
            raise HTTPException(status_code=400,detail="No seats available")

        if request.status == RequestStatus.APPROVED.value:
            raise HTTPException(status_code=400,detail="Request already approved")

        if request.status == RequestStatus.REJECTED.value:
            raise HTTPException(status_code=400,detail="Rejected request cannot be approved")
        
        request.status = RequestStatus.APPROVED.value

        trip.available_seats -= 1

        group_details=db.query(ChatRoom).filter(ChatRoom.trip_id==trip.trip_id).first()

        if not group_details:
             group=ChatRoom(trip_id=trip.trip_id,owner_id=trip.user_id,group_name=f"{trip.pickup_location} to {trip.destination}")

             db.add(group)
             db.flush()  # gets chat_id without commit

            # Add owner as first participant
             owner_participant = ChatParticipant(chat_id=group.group_id,user_id=trip.user_id)
             db.add(owner_participant)

        else:         
            group = group_details

        participant_exists = db.query(ChatParticipant).filter(ChatParticipant.chat_id == group.group_id,ChatParticipant.user_id == request.requester_id).first()

        if not participant_exists:

            participant = ChatParticipant(chat_id=group.group_id,user_id=request.requester_id)
            db.add(participant)


        if trip.available_seats == 0:
            trip.status = TripStatus.FULL.value

        db.commit()

        background_tasks.add_task(
        send_trip_request_email,
        receiver_email=requester.email_id,
        status=RequestStatus.APPROVED.value,
        pickup_location=trip.pickup_location,
        destination=trip.destination
        )

        return {
            "message": "Request approved"
        }

    @staticmethod
    def reject_request(db: Session,current_user: User,request_id: UUID,background_tasks: BackgroundTasks):

        request = (db.query(TripRequest).filter(TripRequest.request_id == request_id).first())

        if not request:
            raise HTTPException(status_code=404,detail="Request not found")

        requester = db.query(User).filter(User.user_id == request.requester_id).first()

        if not requester:
            raise HTTPException(status_code=404,detail="Requester not found")

        trip = db.query(Trip).filter(Trip.trip_id == request.trip_id).first()

        if not trip:
            raise HTTPException(status_code=404,detail="Trip not found")

        if trip.user_id != current_user.user_id:
            raise HTTPException(status_code=403,detail="Access denied")

        if request.status == RequestStatus.REJECTED.value:
                raise HTTPException(status_code=400,detail="Request already rejected")

        if request.status==RequestStatus.APPROVED.value:
            trip.available_seats += 1
            if trip.status == TripStatus.FULL.value:
                trip.status=TripStatus.OPEN.value

        request.status = RequestStatus.REJECTED.value

        db.commit()

        background_tasks.add_task(
        send_trip_request_email,
        receiver_email=requester.email_id,
        status=RequestStatus.REJECTED.value,
        pickup_location=trip.pickup_location,
        destination=trip.destination
        )

        return {
            "message": "Request rejected"
        }
        