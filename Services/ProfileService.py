from Models import User


class ProfileService:

    @staticmethod
    def viewprofile(current_user: User):

        return {
            "username": current_user.username,
            "email_id": current_user.email_id,
            "member_since": current_user.created_at.year
        }