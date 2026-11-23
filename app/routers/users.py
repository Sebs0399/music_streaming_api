from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import get_user_service
from app.schemas.user_schema import ApiResponse, UserCreate, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse)
def create_user(data: UserCreate, service: UserService = Depends(get_user_service)):
    return ApiResponse(message="User created successfully", data=service.create(data))


@router.get("", response_model=ApiResponse)
def list_users(service: UserService = Depends(get_user_service)):
    return ApiResponse(message="Users retrieved successfully", data=service.list())


@router.get("/{user_id}", response_model=ApiResponse)
def get_user(user_id: str, service: UserService = Depends(get_user_service)):
    return ApiResponse(message="User retrieved successfully", data=service.get(user_id))


@router.put("/{user_id}", response_model=ApiResponse)
def update_user(
    user_id: str, data: UserUpdate, service: UserService = Depends(get_user_service)
):
    return ApiResponse(
        message="User updated successfully", data=service.update(user_id, data)
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: str, service: UserService = Depends(get_user_service)):
    service.delete(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
