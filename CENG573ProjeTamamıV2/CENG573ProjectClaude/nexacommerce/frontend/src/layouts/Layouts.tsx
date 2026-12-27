import { useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { SearchBar } from "../components/shop";
import { Spinner } from "../components/ui";
import { useApp } from "../contexts/AppContext";

export function MainLayout() {
  const { user, store, cartCount, logout } = useApp();
  const navigate = useNavigate();
  const staff = user?.permissions.includes("dashboard:view");
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
          <Link to="/" className="text-xl font-bold text-indigo-700">NexaCommerce</Link>
          <div className="order-last w-full md:order-none md:w-auto md:flex-1"><SearchBar /></div>
          <nav className="ml-auto flex flex-wrap items-center gap-3 text-sm">
            <Link to="/products" className="link">Shop</Link>
            <Link to="/cart" className="link">Cart ({cartCount})</Link>
            {user ? (
              <>
                <Link to="/account" className="link">{user.first_name}</Link>
                {staff && <Link to="/admin" className="link">Admin</Link>}
                {user.roles.includes("super_admin") && <Link to="/superadmin" className="link">Super admin</Link>}
                <button className="btn-light" onClick={async () => { await logout(); navigate("/"); }}>Log out</button>
              </>
            ) : (
              <>
                <Link to="/login" className="link">Log in</Link>
                <Link to="/register" className="btn">Register</Link>
              </>
            )}
          </nav>
        </div>
      </header>
      {store?.maintenance.enabled && <div className="bg-amber-200 px-4 py-2 text-center text-sm">{store.maintenance.message}</div>}
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6"><Outlet /></main>
      <footer className="border-t bg-white py-6 text-center text-sm text-slate-500">
        <div className="flex justify-center gap-4"><Link to="/contact">Contact</Link><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link></div>
        <p className="mt-2">Demonstration store. No real products or payments.</p>
      </footer>
    </div>
  );
}

/** Route guard for convenience only; the API enforces every permission independently. */
export function Guard({ role, permission }: { role?: string; permission?: string }) {
  const { user, ready } = useApp();
  const location = useLocation();
  if (!ready) return <Spinner />;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  if ((role && !user.roles.includes(role)) || (permission && !user.permissions.includes(permission))) {
    return <div role="alert" className="card">You do not have access to this area.</div>;
  }
  return <Outlet />;
}

export function SideLayout({ title, links }: { title: string; links: [string, string, string?][] }) {
  const { can } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <div className="gap-6 md:flex">
      <aside className="mb-4 md:w-52 md:shrink-0">
        <button className="btn-light w-full md:hidden" onClick={() => setOpen(!open)}>{title} menu</button>
        <nav className={`${open ? "block" : "hidden"} card mt-2 md:mt-0 md:block`} onClick={() => setOpen(false)}>
          <h2 className="h2">{title}</h2>
          {links.filter(([, , permission]) => !permission || can(permission)).map(([to, label]) => (
            <NavLink key={to} to={to} end className={({ isActive }) => `block rounded px-2 py-1 text-sm ${isActive ? "bg-indigo-100 font-semibold text-indigo-800" : "hover:bg-slate-100"}`}>{label}</NavLink>
          ))}
        </nav>
      </aside>
      <section className="min-w-0 flex-1"><Outlet /></section>
    </div>
  );
}
