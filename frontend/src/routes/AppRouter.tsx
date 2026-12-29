import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom';
import {
  Bell,
  Building2,
  ClipboardList,
  FilePlus2,
  FileText,
  LayoutDashboard,
  UserCircle2,
} from 'lucide-react';

import { PortalLayout, type SidebarNavItem } from '@/components/layout/PortalLayout';
import { useAuth } from '@/context/AuthContext';
import { CitizenComplaintDetailPage } from '@/pages/citizen/CitizenComplaintDetailPage';
import { CitizenDashboardPage } from '@/pages/citizen/CitizenDashboardPage';
import { CitizenLandingPage } from '@/pages/citizen/CitizenLandingPage';
import { CitizenLoginPage } from '@/pages/citizen/CitizenLoginPage';
import { CitizenRegisterPage } from '@/pages/citizen/CitizenRegisterPage';
import { MyComplaintsPage } from '@/pages/citizen/MyComplaintsPage';
import { ReportIssuePage } from '@/pages/citizen/ReportIssuePage';
import { GovernmentComplaintDetailPage } from '@/pages/government/GovernmentComplaintDetailPage';
import { GovernmentComplaintsPage } from '@/pages/government/GovernmentComplaintsPage';
import { GovernmentDashboardPage } from '@/pages/government/GovernmentDashboardPage';
import { GovernmentDepartmentsPage } from '@/pages/government/GovernmentDepartmentsPage';
import { GovernmentLandingPage } from '@/pages/government/GovernmentLandingPage';
import { GovernmentLoginPage } from '@/pages/government/GovernmentLoginPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { PortalHomePage } from '@/pages/PortalHomePage';
import { NotificationsPage } from '@/pages/shared/NotificationsPage';
import { ProfilePage } from '@/pages/shared/ProfilePage';
import { ProtectedRoute } from '@/routes/ProtectedRoute';

function CitizenShell() {
  const { unreadCount } = useAuth();
  const navItems: SidebarNavItem[] = [
    { to: '/citizen/dashboard', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
    { to: '/citizen/report', label: 'Report Issue', icon: <FilePlus2 className="h-4 w-4" /> },
    { to: '/citizen/complaints', label: 'My Complaints', icon: <FileText className="h-4 w-4" /> },
    {
      to: '/citizen/notifications',
      label: 'Notifications',
      icon: <Bell className="h-4 w-4" />,
      badge: unreadCount,
    },
    { to: '/citizen/profile', label: 'Profile', icon: <UserCircle2 className="h-4 w-4" /> },
  ];

  return (
    <PortalLayout
      portalName="CivicSense"
      portalTagline="Citizen Portal"
      variant="citizen"
      navItems={navItems}
    />
  );
}

function GovernmentShell() {
  const { unreadCount } = useAuth();
  const navItems: SidebarNavItem[] = [
    { to: '/government/dashboard', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
    {
      to: '/government/complaints',
      label: 'Assigned Queue',
      icon: <ClipboardList className="h-4 w-4" />,
    },
    {
      to: '/government/departments',
      label: 'Departments',
      icon: <Building2 className="h-4 w-4" />,
    },
    {
      to: '/government/my-reports',
      label: 'My Personal Reports',
      icon: <FileText className="h-4 w-4" />,
    },
    {
      to: '/government/report',
      label: 'Report Personal Issue',
      icon: <FilePlus2 className="h-4 w-4" />,
    },
    {
      to: '/government/notifications',
      label: 'Notifications',
      icon: <Bell className="h-4 w-4" />,
      badge: unreadCount,
    },
    { to: '/government/profile', label: 'Profile', icon: <UserCircle2 className="h-4 w-4" /> },
  ];

  return (
    <PortalLayout
      portalName="CivicSense Official"
      portalTagline="Government Portal"
      variant="government"
      navItems={navItems}
    />
  );
}

const router = createBrowserRouter([
  { path: '/', element: <PortalHomePage /> },

  // Citizen Portal — Public
  { path: '/citizen', element: <CitizenLandingPage /> },
  { path: '/citizen/login', element: <CitizenLoginPage /> },
  { path: '/citizen/register', element: <CitizenRegisterPage /> },

  // Citizen Portal — Protected
  {
    element: <ProtectedRoute requiredPortal="citizen" />,
    children: [
      {
        element: <CitizenShell />,
        children: [
          { path: '/citizen/dashboard', element: <CitizenDashboardPage /> },
          { path: '/citizen/report', element: <ReportIssuePage /> },
          { path: '/citizen/complaints', element: <MyComplaintsPage /> },
          { path: '/citizen/complaints/:issueId', element: <CitizenComplaintDetailPage /> },
          {
            path: '/citizen/notifications',
            element: <NotificationsPage portal="citizen" />,
          },
          { path: '/citizen/profile', element: <ProfilePage portal="citizen" /> },
        ],
      },
    ],
  },

  // Government Official Portal — Public (NO public registration page!)
  { path: '/government', element: <GovernmentLandingPage /> },
  { path: '/government/login', element: <GovernmentLoginPage /> },

  // Government Official Portal — Protected
  {
    element: <ProtectedRoute requiredPortal="government" />,
    children: [
      {
        element: <GovernmentShell />,
        children: [
          { path: '/government/dashboard', element: <GovernmentDashboardPage /> },
          { path: '/government/complaints', element: <GovernmentComplaintsPage /> },
          { path: '/government/complaints/:issueId', element: <GovernmentComplaintDetailPage /> },
          { path: '/government/departments', element: <GovernmentDepartmentsPage /> },
          {
            path: '/government/my-reports',
            element: (
              <MyComplaintsPage
                reportPath="/government/report"
                detailBasePath="/government/my-reports"
                heading="My Personal Reports"
                subtitle="Civic complaints you personally submitted (separate from official duty assignments)."
              />
            ),
          },
          {
            path: '/government/my-reports/:issueId',
            element: (
              <CitizenComplaintDetailPage
                backPath="/government/my-reports"
                backLabel="Back to My Personal Reports"
              />
            ),
          },
          {
            path: '/government/report',
            element: (
              <ReportIssuePage
                listPath="/government/my-reports"
                dashboardPath="/government/dashboard"
                heading="Report a Personal Civic Issue"
                subtitle="Submit a personal civic complaint using the same routing workflow as citizens. This grants no extra privileges."
              />
            ),
          },
          {
            path: '/government/notifications',
            element: <NotificationsPage portal="government" />,
          },
          { path: '/government/profile', element: <ProfilePage portal="government" /> },
        ],
      },
    ],
  },

  // Friendly redirects for legacy Phase 1 paths
  { path: '/login', element: <Navigate to="/citizen/login" replace /> },
  { path: '/register', element: <Navigate to="/citizen/register" replace /> },
  { path: '/admin', element: <Navigate to="/government/login" replace /> },

  { path: '*', element: <NotFoundPage /> },
]);

export function AppRouter() {
  return <RouterProvider router={router} />;
}
