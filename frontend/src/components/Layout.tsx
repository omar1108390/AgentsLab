import { Link, NavLink, Outlet } from "react-router";

export default function Layout() {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand">
            <img src="/favicon.svg" alt="" />
            DataOnboard AI
          </Link>
          <nav className="nav">
            <NavLink to="/" end>Sources</NavLink>
            <NavLink to="/new">New source</NavLink>
          </nav>
          <div className="topbar-links">
            <a href="/swagger-ui.html" target="_blank" rel="noreferrer">REST API docs</a>
          </div>
        </div>
      </header>
      <main>
        <Outlet />
      </main>
    </>
  );
}
