import { Link } from "react-router-dom";
import { useApp } from "../contexts/AppContext";

export function Contact() {
  const { store } = useApp();
  return (
    <div className="card max-w-2xl">
      <h1 className="h1">Contact</h1>
      <p>Email: {store?.support_email}</p>
      <p className="mt-2">Registered customers can <Link className="link" to="/account/support">open a support ticket</Link>.</p>
    </div>
  );
}

export const Privacy = () => (
  <div className="card max-w-2xl space-y-2">
    <h1 className="h1">Privacy policy</h1>
    <p>This is a demonstration application for local academic evaluation. Enter synthetic data only.</p>
    <p>It stores account details, addresses, orders, support messages, uploaded files and security logs (IP address, browser) in a local database.</p>
    <p>Payment card numbers are never collected or stored. Payments use a mock provider or Stripe test mode.</p>
    <p>One essential cookie keeps you signed in. A cart token is kept in your browser's local storage.</p>
  </div>
);

export const Terms = () => (
  <div className="card max-w-2xl space-y-2">
    <h1 className="h1">Terms and conditions</h1>
    <p>No goods are sold and no money changes hands. All products, prices and accounts are synthetic.</p>
    <p>Returns can be requested within 30 days of delivery. Shipping charges are not refunded by returns.</p>
    <p>Do not upload personal or unlawful content.</p>
  </div>
);

export const NotFound = () => (
  <div className="card text-center"><h1 className="h1">404 — Page not found</h1><Link className="link" to="/">Back to the homepage</Link></div>
);
