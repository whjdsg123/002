from rest_framework import serializers
from django.contrib.auth.hashers import make_password
from .models import User, Department, Major, Class, UserRole


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ['id', 'name', 'code', 'description', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class MajorSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    
    class Meta:
        model = Major
        fields = ['id', 'name', 'code', 'department', 'department_name', 'description', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class ClassSerializer(serializers.ModelSerializer):
    major_name = serializers.CharField(source='major.name', read_only=True)
    department_name = serializers.CharField(source='major.department.name', read_only=True)
    
    class Meta:
        model = Class
        fields = ['id', 'name', 'code', 'major', 'major_name', 'department_name', 'grade', 'student_count', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class UserSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    gender_display = serializers.CharField(source='get_gender_display', read_only=True)
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'email', 'phone',
            'role', 'role_display', 'department', 'department_name',
            'id_number', 'student_id', 'teacher_id', 'gender', 'gender_display',
            'birth_date', 'address', 'avatar', 'is_active', 'date_joined'
        ]
        read_only_fields = ['date_joined', 'is_active']
    
    def create(self, validated_data):
        if 'password' in validated_data:
            validated_data['password'] = make_password(validated_data['password'])
        return super().create(validated_data)
    
    def update(self, instance, validated_data):
        if 'password' in validated_data:
            validated_data['password'] = make_password(validated_data['password'])
        return super().update(instance, validated_data)


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)
    confirm_password = serializers.CharField(write_only=True, required=True)
    
    class Meta:
        model = User
        fields = [
            'username', 'password', 'confirm_password', 'first_name', 'last_name',
            'email', 'phone', 'role', 'department', 'student_id', 'teacher_id'
        ]
    
    def validate(self, data):
        if data['password'] != data['confirm_password']:
            raise serializers.ValidationError("两次输入的密码不一致")
        return data
    
    def create(self, validated_data):
        validated_data.pop('confirm_password')
        validated_data['password'] = make_password(validated_data['password'])
        return super().create(validated_data)


class UserProfileSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'email', 'phone',
            'role', 'role_display', 'department', 'department_name',
            'student_id', 'teacher_id', 'gender', 'birth_date', 'address', 'avatar'
        ]
        read_only_fields = ['id', 'username', 'role']


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True, write_only=True)
    new_password = serializers.CharField(required=True, write_only=True)
    confirm_password = serializers.CharField(required=True, write_only=True)
    
    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError("两次输入的新密码不一致")
        if len(data['new_password']) < 8:
            raise serializers.ValidationError("密码长度不能少于8位")
        return data
