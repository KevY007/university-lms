'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import RoleSpecificContent from '@/components/RoleSpecificContent';
import { fetchUser } from '@/lib/api';
import { User } from '@/lib/api';

export default function DashboardPage() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const getDisplayName = (user: User): string => {
    if (user.first_name || user.last_name) {
      return `${user.first_name || ''} ${user.last_name || ''}`.trim();
    }
    return 'User';
  };

  useEffect(() => {
    const getUser = async () => {
      try {
        const userData = await fetchUser();
        setUser(userData);
      } catch (error) {
        console.error('Failed to fetch user:', error);
        router.push('/login');
      } finally {
        setLoading(false);
      }
    };

    getUser();
  }, [router]);

  if (loading) {
    return (
      <div className="container flex items-center justify-center">
        <div className="text-lg">Loading...</div>
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="container">
      <Card className="space-y-6">
        <div className="flex justify-between items-start">
          <div>
            <h1 className="text-2xl font-bold">Welcome, {getDisplayName(user)}!</h1>
            <p className="text-gray-600">{user.email}</p>
          </div>
          <span className={`px-3 py-1 rounded-full text-xs font-semibold ${
            user.role === 'Student' ? 'bg-blue-100 text-blue-800' :
            user.role === 'Faculty' ? 'bg-green-100 text-green-800' :
            'bg-purple-100 text-purple-800'
          }`}>
            {user.role.charAt(0).toUpperCase() + user.role.slice(1)}
          </span>
        </div>

        <RoleSpecificContent user={user} />

        <div className="pt-4 border-t border-gray-200">
          <Button 
            variant="outline" 
            onClick={() => {
              // In a real app, you'd call a logout API
              document.cookie = 'token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;';
              router.push('/login');
            }}
          >
            Logout
          </Button>
        </div>
      </Card>
    </div>
  );
}