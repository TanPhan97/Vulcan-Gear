// Vulcan Gear panel in the Task Pane of SOLIDWORKS: starts the program, shows what the active part is, and
// opens the project that is stored in it. Compiled by addin/build.ps1 with the C# 5 compiler of Windows.
// In an assembly that Vulcan Gear has built it moves the belt or chain with the wheels; everything else it
// only reads.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Win32;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swpublished;

[assembly: AssemblyTitle("Vulcan Gear Task Pane")]
[assembly: AssemblyCompany("Vulcan Augmetics")]
[assembly: AssemblyVersion("1.0.0.0")] // written into the registry: never change it
[assembly: AssemblyFileVersion("1.1.0.1")] // raise it with every change, or the installer keeps the old file
[assembly: ComVisible(false)]

namespace VulcanGear
{
    [ComVisible(true), Guid("7C1B5B0E-3B7C-4B52-9C40-5A2E6C1D8F63"), ProgId("VulcanGear.Addin")]
    [ClassInterface(ClassInterfaceType.None)]
    public class Addin : ISwAddin
    {
        SldWorks app;
        ITaskpaneView pane;
        Panel panel;

        public bool ConnectToSW(object ThisSW, int Cookie)
        {
            try
            {
                app = (SldWorks)ThisSW;
                string folder = Path.Combine(Path.GetDirectoryName(typeof(Addin).Assembly.Location), "icons");
                string[] icons = new string[6];
                int[] sizes = { 20, 32, 40, 64, 96, 128 };
                for (int i = 0; i < 6; i++) icons[i] = Path.Combine(folder, "gear" + sizes[i] + ".png");
                pane = app.CreateTaskpaneView3(icons, "Vulcan Gear");
                panel = new Panel(app);
                pane.DisplayWindowFromHandlex64(panel.Handle.ToInt64());
                return true;
            }
            catch (Exception e)
            {
                Trace.WriteLine("Vulcan Gear add-in: " + e);
                return false;
            }
        }

        public bool DisconnectFromSW()
        {
            if (panel != null) panel.End();
            if (pane != null) { pane.DeleteView(); Marshal.ReleaseComObject(pane); pane = null; }
            if (panel != null) { panel.Dispose(); panel = null; }
            app = null;
            GC.Collect();
            GC.WaitForPendingFinalizers();
            return true;
        }
    }

    /// The belt or chain of the assembly in front follows wheel 1. Its teeth or links are a chain component pattern:
    /// only the first ones are moved, and the assembly of the belt is rebuilt. The same as `leaders` in loops.py.
    [ComVisible(false)]
    public class Follower
    {
        const double MM = 0.001;
        readonly SldWorks app;
        readonly IMathUtility maths;
        IModelDoc2 doc, loop;
        IComponent2 wheel, belt;
        readonly List<IComponent2> leaders = new List<IComponent2>(), teeth = new List<IComponent2>();
        readonly List<KeyValuePair<IComponent2, double>> turning = new List<KeyValuePair<IComponent2, double>>();
        bool chain;
        double r1, r2, rho1, rho2, a, start, pitch, z, phase, reach, last = double.NaN;
        double beta, one, two, three, length;
        DateTime rest = DateTime.MinValue;
        int size; // components of `doc` when it was looked at
        DateTime seen;

        public Follower(SldWorks app) { this.app = app; maths = (IMathUtility)app.GetMathUtility(); }

        public bool Ready { get { return wheel != null; } }

        void Forget()
        {
            doc = loop = null;
            wheel = belt = null;
            leaders.Clear();
            teeth.Clear();
            turning.Clear();
        }

        static string Id(IModelDoc2 m)
        {
            string id = m == null ? "" : m.GetCustomInfoValue("", "Vulcan Gear ID") ?? "";
            return id.Substring(id.IndexOf('/') + 1);
        }

        /// Is this still the document that was looked at? The components of a closed one must not be touched.
        public bool Same(IModelDoc2 now) { return ReferenceEquals(now, doc); }

        /// Another program is changing things.
        public void Doubt() { seen = DateTime.MinValue; }

        /// Finds wheels and belt in this document: again when components came or went, and now and then.
        public void Look(IModelDoc2 now)
        {
            try
            {
                var assembly = now as IAssemblyDoc;
                if (Ready && Same(now) && assembly.GetComponentCount(true) == size && DateTime.Now < seen.AddSeconds(10)) return;
                double before = Ready && Same(now) ? last : double.NaN;
                Forget();
                last = before;
                if (assembly == null || string.IsNullOrEmpty(now.GetCustomInfoValue("", "Vulcan Gear ID"))) return;
                IComponent2 first = null;
                foreach (IComponent2 c in Children(assembly))
                {
                    var m = c.GetModelDoc2() as IModelDoc2;
                    string id = Id(m);
                    if (id == "loop") { belt = c; loop = m; }
                    else if (id == "1") first = c;
                }
                if (first == null || loop == null || !Read(loop.GetCustomInfoValue("", "Vulcan Gear motion"))) { Forget(); return; }
                foreach (IComponent2 c in Children(assembly))
                {
                    string id = Id(c.GetModelDoc2() as IModelDoc2);
                    if (id == "1" || id == "key1") turning.Add(new KeyValuePair<IComponent2, double>(c, 1));
                    if (id == "2" || id == "key2") turning.Add(new KeyValuePair<IComponent2, double>(c, rho1 / rho2));
                }
                // the first component of each part leads; the pattern has numbered its own ones later
                var lowest = new SortedDictionary<string, KeyValuePair<int, IComponent2>>();
                foreach (IComponent2 c in Children((IAssemblyDoc)loop))
                {
                    string id = Id(c.GetModelDoc2() as IModelDoc2);
                    int n = int.Parse(c.Name2.Substring(c.Name2.LastIndexOf('-') + 1));
                    if (id == "loop2" && !chain) teeth.Add(c);
                    if (id.StartsWith("loop") && (!lowest.ContainsKey(id) || n < lowest[id].Key))
                        lowest[id] = new KeyValuePair<int, IComponent2>(n, c);
                }
                foreach (var pair in lowest) if (chain || pair.Key != "loop1") leaders.Add(pair.Value.Value);
                if (leaders.Count != (chain ? 2 : 1)) { Forget(); return; }
                size = assembly.GetComponentCount(true);
                seen = DateTime.Now;
                doc = now;
                wheel = first;
            }
            catch (Exception) { Forget(); }
        }

        static IEnumerable<IComponent2> Children(IAssemblyDoc assembly)
        {
            var all = assembly.GetComponents(true) as object[];
            if (all != null) foreach (object c in all) yield return (IComponent2)c;
        }

        bool Read(string text)
        {
            string[] p = (text ?? "").Split(';');
            if (p.Length != 11) return false;
            var v = new double[10];
            for (int i = 0; i < 10; i++)
                if (!double.TryParse(p[i + 1], NumberStyles.Float, CultureInfo.InvariantCulture, out v[i])) return false;
            chain = p[0] == "chain";
            r1 = v[0]; r2 = v[1]; rho1 = v[2]; rho2 = v[3]; a = v[4]; start = v[5]; pitch = v[6]; z = v[7]; phase = v[8]; reach = v[9];
            beta = Math.Acos((r1 - r2) / a);
            double straight = a * Math.Sin(beta);
            one = rho1 * (2 * Math.PI - 2 * beta);
            two = one + straight;
            three = two + rho2 * 2 * beta;
            length = three + straight;
            return true;
        }

        static double Rest(double x, double of) { x %= of; return x < 0 ? x + of : x; }

        /// Point of the path and the direction that looks out of the loop (drives.py, Band.at).
        double[] At(double s)
        {
            s = Rest(s, length);
            double sin = Math.Sin(beta), cos = Math.Cos(beta), t;
            if (s <= one) { t = beta + s / rho1; return new[] { r1 * Math.Cos(t), r1 * Math.Sin(t), t }; }
            if (s <= two) return new[] { r1 * cos + (s - one) * sin, -r1 * sin + (s - one) * cos, -beta };
            if (s <= three) { t = -beta + (s - two) / rho2; return new[] { a + r2 * Math.Cos(t), r2 * Math.Sin(t), t }; }
            return new[] { a + r2 * cos - (s - three) * sin, r2 * sin + (s - three) * cos, beta };
        }

        /// x, y, direction of every leader.
        List<double[]> Places(double turn, double aside = 0)
        {
            var all = new List<double[]>();
            double way = rho1 * turn + aside * pitch;
            int kinds = chain ? 2 : 1;
            for (int k = 0; k < kinds; k++)
            {
                double s = start + Rest(way + k * pitch, kinds * pitch) - (chain ? 0 : reach);
                double[] p = At(s), q = At(s + 2 * reach);
                all.Add(new[] { (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, Math.Atan2(q[1] - p[1], q[0] - p[0]) });
            }
            return all;
        }

        static double[] Numbers(IComponent2 c) { return (double[])((MathTransform)c.Transform2).ArrayData; }

        double Off(List<double[]> places)
        {
            double worst = 0;
            for (int i = 0; i < leaders.Count; i++)
            {
                double[] m = Numbers(leaders[i]);
                worst = Math.Max(worst, Math.Abs(m[9] / MM - places[i][0]) + Math.Abs(m[10] / MM - places[i][1]));
            }
            return worst;
        }

        /// How far wheel 1 has turned, seen from the belt: 0 to one turn.
        double Turn()
        {
            double[] w = Numbers(wheel), b = Numbers(belt);
            double x = 0, y = 0;
            for (int i = 0; i < 3; i++) { x += w[i] * b[i]; y += w[i] * b[3 + i]; }
            return Rest(Math.Atan2(y, x) - phase, 2 * Math.PI);
        }

        /// The user may be dragging a wheel meanwhile.
        public void Follow()
        {
            if (!Ready || DateTime.Now < rest) return;
            try
            {
                if (app.CommandInProgress || doc.SketchManager.ActiveSketch != null) return;
                double turn = Turn();
                if (Math.Abs(turn - last) < 1e-7) return;
                last = turn;
                Lead(turn);
            }
            catch (Exception) { Forget(); }
        }

        void Lead(double turn)
        {
            List<double[]> places = Places(turn);
            double off = Off(places);
            if (chain) // an odd number of teeth: after one turn the inner links are where the outer ones were
            {
                List<double[]> other = Places(turn + 2 * Math.PI);
                double far = Off(other);
                if (far < off) { places = other; off = far; }
            }
            if (off < 1e-3) return; // nothing has moved since it was saved
            DateTime begun = DateTime.Now;
            // see ASIDE in loops.py
            foreach (double aside in new[] { 0, 0.013, -0.013, 0.026, -0.026, 0.04, -0.04 })
            {
                if (aside != 0) places = Places(turn, aside);
                Put(places);
                if (!AnyTurnedAround()) break;
            }
            ((IModelView)doc.ActiveView).GraphicsRedraw(null); // not GraphicsRedraw2, nor a rebuild of `doc`: they stop the drag
            rest = DateTime.Now + TimeSpan.FromTicks((DateTime.Now - begun).Ticks / 2); // leaves SOLIDWORKS some time
        }

        void Put(List<double[]> places)
        {
            for (int i = 0; i < leaders.Count; i++)
            {
                double c = Math.Cos(places[i][2]), s = Math.Sin(places[i][2]);
                leaders[i].Transform2 = Matrix(new[] { c, s, 0, -s, c, 0, 0, 0, 1, places[i][0] * MM, places[i][1] * MM, z * MM, 1, 0, 0, 0 });
            }
            loop.EditRebuild3();
        }

        /// The teeth run counter-clockwise around a point in the middle of the belt; the links of a chain look the
        /// same the other way round.
        bool AnyTurnedAround()
        {
            foreach (IComponent2 c in teeth)
            {
                double[] m = Numbers(c);
                if ((m[9] / MM - a / 2) * m[1] - m[10] / MM * m[0] <= 0) return true;
            }
            return false;
        }

        MathTransform Matrix(double[] m) { return (MathTransform)maths.CreateTransform(m); }

        /// Turns wheel 1 by this angle and everything that goes with it.
        public void Step(double angle)
        {
            if (!Ready || app.CommandInProgress) return;
            try
            {
                foreach (var pair in turning)
                {
                    double[] m = Numbers(pair.Key);
                    double c = Math.Cos(angle * pair.Value), s = Math.Sin(angle * pair.Value);
                    for (int i = 0; i < 3; i++)
                    {
                        double x = m[i], y = m[3 + i];
                        m[i] = c * x + s * y;
                        m[3 + i] = c * y - s * x;
                    }
                    pair.Key.Transform2 = Matrix(m);
                }
                last = Turn();
                Lead(last);
            }
            catch (Exception) { Forget(); }
        }

        /// The mates take over again.
        public void Settle()
        {
            try { if (Ready) doc.EditRebuild3(); }
            catch (Exception) { Forget(); }
        }
    }

    [ComVisible(false)]
    public class Panel : UserControl
    {
        const string Own = @"Software\Vulcan Augmetics\Vulcan Gear";
        // the custom properties that Vulcan Gear writes, and their names in Vietnamese
        static readonly string[,] Shown = {
            { "Gear type", "Loại" }, { "Teeth", "Số răng" }, { "Links", "Số mắt xích" }, { "Normal module", "Module pháp" },
            { "Pressure angle", "Góc áp lực" }, { "Helix angle", "Góc nghiêng" }, { "Hand", "Chiều nghiêng" },
            { "Profile shift x", "Hệ số dịch chỉnh x" }, { "Belt", "Dây đai" }, { "Chain", "Xích" }, { "Pitch", "Bước" },
            { "Length", "Chiều dài" }, { "Pitch diameter", "Đường kính vòng chia" }, { "Tip diameter", "Đường kính vòng đỉnh" },
            { "Root diameter", "Đường kính vòng chân" }, { "Backlash", "Khe hở cạnh răng" }, { "Accuracy ISO 1328-1", "Cấp chính xác" },
            { "Gear material", "Vật liệu" }, { "Key", "Then" } };

        readonly SldWorks app;
        readonly Label name = new Label(), hint = new Label();
        readonly TableLayoutPanel rows = new TableLayoutPanel();
        readonly Button start, edit;
        readonly Button play;
        readonly Timer timer = new Timer { Interval = 1000 }, quick = new Timer { Interval = 30 };
        readonly Follower follower;
        DateTime step;
        bool playing, offered, look = true, move, busy;
        int press; // clicks on `play` that wait
        readonly bool vi;
        string shown;

        [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr window);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr window, uint message, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window, out Box box);
        [StructLayout(LayoutKind.Sequential)] struct Box { public int Left, Top, Right, Bottom; }

        /// SOLIDWORKS sizes the panel only when the Task Pane changes, not when the add-in is loaded into an open one.
        void Fill()
        {
            Box b;
            IntPtr pane = GetParent(Handle);
            if (pane != IntPtr.Zero && GetClientRect(pane, out b) && b.Right > 50 && b.Bottom > 50 && (b.Right != Width || b.Bottom != Height))
                SetBounds(0, 0, b.Right, b.Bottom);
        }

        string Say(string english, string vietnamese) { return vi ? vietnamese : english; }

        static string Setting(string value)
        {
            foreach (RegistryKey root in new[] { Registry.CurrentUser, Registry.LocalMachine })
                using (RegistryKey k = root.OpenSubKey(Own))
                {
                    string s = k == null ? null : k.GetValue(value) as string;
                    if (!string.IsNullOrEmpty(s)) return s;
                }
            return "";
        }

        public Panel(SldWorks app)
        {
            this.app = app;
            vi = Setting("Language") != "en";
            Font = new Font("Segoe UI", 9f);
            BackColor = Color.White;
            AutoScroll = true;
            Padding = new Padding(12);
            start = Make(Say("Open Vulcan Gear", "Mở Vulcan Gear"), true);
            edit = Make(Say("Edit this gear in Vulcan Gear", "Sửa bánh răng này trong Vulcan Gear"), false);
            start.Click += delegate { Launch(""); };
            edit.Click += delegate { Launch(" --from-solidworks"); };
            play = Make("", false);
            play.Click += delegate { press++; };
            follower = new Follower(app);
            name.Dock = hint.Dock = rows.Dock = DockStyle.Top;
            name.AutoSize = hint.AutoSize = false;
            name.Height = 34;
            name.Font = new Font("Segoe UI Semibold", 10.5f);
            name.TextAlign = ContentAlignment.BottomLeft;
            hint.Height = 64;
            hint.ForeColor = Color.DimGray;
            rows.ColumnCount = 2;
            rows.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 52));
            rows.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 48));
            rows.AutoSize = true;
            Controls.AddRange(new Control[] { hint, rows, name, play, Gap(), edit, Gap(), start }); // docked from the bottom up
            CreateHandle();
            // The timers only say what is due. They also run in the middle of a command, while SOLIDWORKS opens or
            // closes a document: asking it for anything then ends in a crash. It is asked when it reports to be idle.
            // No other events: they come before the properties are written, and while documents close.
            timer.Tick += delegate { Fill(); look = true; };
            timer.Start();
            quick.Tick += delegate
            {
                move = true;
                if (playing) PostMessage(Handle, 0, IntPtr.Zero, IntPtr.Zero); // SOLIDWORKS reports idle after a message
            };
            quick.Start();
            ((DSldWorksEvents_Event)app).OnIdleNotify += Idle;
        }

        int Idle()
        {
            if (busy || IsDisposed) return 0;
            busy = true;
            try
            {
                if (app.CommandInProgress) { follower.Doubt(); return 0; } // another program is working
                if (follower.Ready && !follower.Same(app.IActiveDoc2)) look = true; // closed, or another one is in front
                if (look) { look = false; Look(); }
                if (press > 0)
                {
                    if (press % 2 == 1) Play(!playing);
                    press = 0;
                }
                if (move) { move = false; Quick(); }
            }
            catch (Exception) { playing = false; } // nothing may reach SOLIDWORKS
            finally { busy = false; }
            return 0;
        }

        /// SOLIDWORKS lets go of the add-in.
        public void End()
        {
            timer.Stop();
            quick.Stop();
            try { ((DSldWorksEvents_Event)app).OnIdleNotify -= Idle; }
            catch (Exception) { }
        }

        void Play(bool on)
        {
            if (playing && !on) follower.Settle();
            playing = on && follower.Ready;
            step = DateTime.Now;
            play.Text = playing ? Say("Stop", "Dừng") : Say("Rotate the wheels", "Quay thử");
        }

        void Quick()
        {
            if (playing && !follower.Ready) Play(false);
            if (playing)
            {
                DateTime now = DateTime.Now;
                follower.Step(0.7 * Math.Min((now - step).TotalSeconds, 0.2));
                step = now;
            }
            else follower.Follow();
        }

        protected override void Dispose(bool all)
        {
            if (all) { timer.Dispose(); quick.Dispose(); }
            base.Dispose(all);
        }

        static Control Gap() { return new Label { Dock = DockStyle.Top, Height = 8 }; }

        static Button Make(string text, bool main)
        {
            Button b = new Button { Text = text, Dock = DockStyle.Top, Height = 34, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand };
            b.BackColor = main ? Color.FromArgb(0xE6, 0x91, 0x38) : Color.White;
            b.ForeColor = Color.FromArgb(0x2B, 0x1C, 0x0A);
            b.FlatAppearance.BorderColor = Color.FromArgb(0xE6, 0x91, 0x38);
            return b;
        }

        void Launch(string option)
        {
            string command = Setting("Command");
            try
            {
                if (command == "") throw new FileNotFoundException(Say("Start Vulcan Gear once by itself.", "Hãy tự mở Vulcan Gear một lần."));
                // "C:\...\program.exe" arguments, or without quotes when there is no space in the path
                bool quoted = command[0] == '"';
                int end = quoted ? command.IndexOf('"', 1) : (command + " ").IndexOf(' ');
                Process.Start(new ProcessStartInfo(command.Substring(quoted ? 1 : 0, end - (quoted ? 1 : 0)),
                    command.Substring(Math.Min(command.Length, end + 1)) + option) { UseShellExecute = false });
            }
            catch (Exception e)
            {
                MessageBox.Show(Say("Vulcan Gear could not be started.", "Không mở được Vulcan Gear.") + "\n" + e.Message, "Vulcan Gear");
            }
        }

        void Look()
        {
            var found = new List<KeyValuePair<string, string>>();
            string title = "", id = "";
            try
            {
                IModelDoc2 doc = app.IActiveDoc2;
                follower.Look(doc);
                if (offered != follower.Ready || play.Text == "") { play.Visible = offered = follower.Ready; Play(false); }
                if (doc != null)
                {
                    title = doc.GetTitle();
                    id = doc.GetCustomInfoValue("", "Vulcan Gear ID") ?? "";
                    string now = title + "\n" + id + "\n" + doc.GetCustomInfoValue("", "Vulcan Gear features");
                    if (follower.Ready) now += "\nmoves";
                    if (now == shown) return;
                    shown = now;
                    for (int i = 0; id != "" && i < Shown.GetLength(0); i++)
                    {
                        string v = doc.GetCustomInfoValue("", Shown[i, 0]);
                        if (!string.IsNullOrEmpty(v)) found.Add(new KeyValuePair<string, string>(Say(Shown[i, 0], Shown[i, 1]), v));
                    }
                }
            }
            catch (Exception) { return; } // the document is just being closed
            if (title == "")
            {
                if (shown == "") return;
                shown = "";
            }
            SuspendLayout();
            rows.SuspendLayout();
            while (rows.Controls.Count > 0) rows.Controls[0].Dispose();
            rows.RowStyles.Clear();
            rows.RowCount = found.Count;
            for (int i = 0; i < found.Count; i++)
            {
                rows.Controls.Add(new Label { Text = found[i].Key, ForeColor = Color.DimGray, AutoSize = true, Margin = new Padding(0, 4, 4, 0) }, 0, i);
                rows.Controls.Add(new Label { Text = found[i].Value, AutoSize = true, Margin = new Padding(0, 4, 0, 0) }, 1, i);
            }
            name.Text = title;
            edit.Enabled = id != "";
            hint.Text = follower.Ready ? Say("Drag a wheel in the window: the belt or chain follows.", "Kéo một bánh trong cửa sổ 3D: đai hoặc xích chạy theo.")
                : id != "" ? "" : title == ""
                ? Say("Open a gear that Vulcan Gear has built to see its data here.", "Mở một bánh răng do Vulcan Gear dựng để xem thông số ở đây.")
                : Say("This document was not built by Vulcan Gear.", "Tài liệu này không do Vulcan Gear dựng.");
            rows.ResumeLayout();
            ResumeLayout();
        }
    }
}
