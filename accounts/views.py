from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth import authenticate, update_session_auth_hash
from django.utils import timezone
from .models import User, Department, Major, Class, UserRole
from .serializers import (
    UserSerializer, UserCreateSerializer, UserProfileSerializer,
    DepartmentSerializer, MajorSerializer, ClassSerializer,
    PasswordChangeSerializer
)
from core.permissions import IsAdmin, IsAdminOrStaff, IsOwnerOrAdmin


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['name', 'code']
    search_fields = ['name', 'code']
    ordering_fields = ['name', 'code', 'created_at']


class MajorViewSet(viewsets.ModelViewSet):
    queryset = Major.objects.select_related('department').all()
    serializer_class = MajorSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['department', 'name', 'code']
    search_fields = ['name', 'code']
    ordering_fields = ['name', 'code', 'created_at']


class ClassViewSet(viewsets.ModelViewSet):
    queryset = Class.objects.select_related('major', 'major__department').all()
    serializer_class = ClassSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['major', 'grade']
    search_fields = ['name', 'code']
    ordering_fields = ['grade', 'name', 'created_at']


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.select_related('department').all()
    permission_classes = [permissions.IsAuthenticated, IsAdmin]
    filterset_fields = ['role', 'department', 'is_active']
    search_fields = ['username', 'first_name', 'last_name', 'email', 'phone', 'student_id', 'teacher_id']
    ordering_fields = ['username', 'date_joined']

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        return UserSerializer

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def me(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)

    @action(detail=False, methods=['put'], permission_classes=[permissions.IsAuthenticated])
    def update_profile(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def change_password(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        if serializer.is_valid():
            old_password = serializer.validated_data['old_password']
            new_password = serializer.validated_data['new_password']
            
            if not request.user.check_password(old_password):
                return Response(
                    {'error': '原密码不正确'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            request.user.set_password(new_password)
            request.user.save()
            update_session_auth_hash(request, request.user)
            
            return Response({'message': '密码修改成功'})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def teachers(self, request):
        teachers = User.objects.filter(role=UserRole.TE, is_active=True)
        serializer = UserSerializer(teachers, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission=[IsAdminOrStaff])
    def students(self, request):
        students = User.objects.filter(role=UserRole.STUDENT)
        
        class_id = request.query_params.get('class_id')
        if class_id:
            from enrollment.models import Enrollment
            enrolled_student_ids = Enrollment.objects.filter(student_class_id=class_id).values_list('student_id', flat=True)
            students = students.filter(id__in=enrolled_student_ids)
        
        serializer = UserSerializer(students, many=True)
        return Response(serializer.data)
