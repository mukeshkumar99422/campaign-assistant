export interface NavItem {
  to: string
  label: string
}

// Adding a page means adding one entry here and one route in app/routes.config.tsx.
export const navItems: NavItem[] = [{ to: '/chat', label: 'Chat' }]
