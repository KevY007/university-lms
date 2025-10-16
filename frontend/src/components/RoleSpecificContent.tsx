import { User } from '@/types';

interface RoleSpecificContentProps {
  user: User;
}

export default function RoleSpecificContent({ user }: RoleSpecificContentProps) {
  const renderContent = () => {
    switch (user.role) {
      case 'Student':
        return (
          <div className="space-y-2">
            <h3 className="text-lg font-semibold text-blue-600">Student Dashboard</h3>
            <p className="text-gray-600">Access your courses and assignments</p>
            <div className="mt-4 p-3 bg-blue-50 rounded-md">
              <p className="text-sm text-blue-800">Upcoming: Math Exam - Tomorrow</p>
            </div>
          </div>
        );
      
      case 'Faculty':
        return (
          <div className="space-y-2">
            <h3 className="text-lg font-semibold text-green-600">Faculty Dashboard</h3>
            <p className="text-gray-600">Manage your classes and grade assignments</p>
            <div className="mt-4 p-3 bg-green-50 rounded-md">
              <p className="text-sm text-green-800">Pending: 3 assignments to grade</p>
            </div>
          </div>
        );
      
      case 'Admin':
        return (
          <div className="space-y-2">
            <h3 className="text-lg font-semibold text-purple-600">Admin Dashboard</h3>
            <p className="text-gray-600">System management and user administration</p>
            <div className="mt-4 p-3 bg-purple-50 rounded-md">
              <p className="text-sm text-purple-800">System Status: All services operational</p>
            </div>
          </div>
        );
      
      default:
        return <p>Unknown role</p>;
    }
  };

  return renderContent();
}