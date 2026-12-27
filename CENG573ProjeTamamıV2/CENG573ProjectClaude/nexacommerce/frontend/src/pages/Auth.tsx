import { ReactNode, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "../api/client";
import { Form } from "../components/ui";
import { useApp } from "../contexts/AppContext";

const Box = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="card mx-auto max-w-md"><h1 className="h1">{title}</h1>{children}</div>
);

export function Login() {
  const { login, notify } = useApp();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/account";
  const [otp, setOtp] = useState(false);
  return (
    <Box title="Log in">
      <Form submitLabel="Log in" fields={[
        { name: "email", label: "Email", type: "email", required: true },
        { name: "password", label: "Password", type: "password", required: true },
        ...(otp ? [{ name: "otp", label: "One-time code", required: true }] : []),
      ]} onSubmit={async (v) => {
        try {
          await login(String(v.email), String(v.password), v.otp ? String(v.otp) : undefined);
          navigate(from, { replace: true });
        } catch (error) {
          if ((error as { response?: { data?: { error?: { code?: string } } } }).response?.data?.error?.code === "otp_required") setOtp(true);
          notify(errorMessage(error), "error");
        }
      }} />
      <p className="mt-3 text-sm"><Link className="link" to="/forgot-password">Forgot your password?</Link> · <Link className="link" to="/register">Create account</Link></p>
    </Box>
  );
}

export function Register() {
  const { run, login } = useApp();
  const navigate = useNavigate();
  return (
    <Box title="Create account">
      <p className="mb-3 text-xs text-slate-500">Passwords need 10+ characters with upper case, lower case and a digit. Use synthetic data only.</p>
      <Form submitLabel="Register" fields={[
        { name: "first_name", label: "First name", required: true }, { name: "last_name", label: "Last name", required: true },
        { name: "email", label: "Email address", type: "email", required: true }, { name: "password", label: "Password", type: "password", required: true },
        { name: "password_confirmation", label: "Confirm password", type: "password", required: true }, { name: "phone", label: "Phone (optional)" },
        { name: "accept_terms", label: "I accept the terms and conditions", type: "checkbox", required: true },
      ]} onSubmit={(v) => run(async () => {
        await api.post("/auth/register", v);
        await login(String(v.email), String(v.password));
        navigate("/account");
      }, "Welcome! Check your inbox to verify your email.")} />
    </Box>
  );
}

export function ForgotPassword() {
  const { run } = useApp();
  return (
    <Box title="Password recovery">
      <Form reset submitLabel="Send reset link" fields={[{ name: "email", label: "Email", type: "email", required: true }]}
        onSubmit={(v) => run(() => api.post("/auth/forgot-password", v), "If the account exists, a reset link has been sent.")} />
    </Box>
  );
}

export function ResetPassword() {
  const { run } = useApp();
  const navigate = useNavigate();
  const [query] = useSearchParams();
  return (
    <Box title="Choose a new password">
      <Form fields={[{ name: "password", label: "New password", type: "password", required: true }]} onSubmit={(v) => run(async () => {
        await api.post("/auth/reset-password", { token: query.get("token"), password: v.password });
        navigate("/login");
      }, "Password updated.")} />
    </Box>
  );
}

export function VerifyEmail() {
  const { user, run, reloadUser } = useApp();
  const [query] = useSearchParams();
  const [done, setDone] = useState(false);
  // An explicit click avoids mail scanners consuming the single-use token.
  return (
    <Box title="Email verification">
      {done ? <p>Your email is verified. <Link className="link" to="/products">Continue shopping</Link></p> : (
        <button className="btn" onClick={() => run(async () => {
          await api.post("/auth/verify-email", { token: query.get("token") });
          setDone(true);
          if (user) await reloadUser();
        })}>Verify my email</button>
      )}
    </Box>
  );
}
