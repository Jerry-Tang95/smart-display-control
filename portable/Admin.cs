using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading.Tasks;
using System.Windows.Forms;

internal static class Admin
{
    static readonly string AddressFile = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "server.txt");

    internal static Uri Address(string text)
    {
        text = text.Trim();
        if (!text.Contains("://")) text = "http://" + text;
        Uri uri;
        if (!Uri.TryCreate(text, UriKind.Absolute, out uri) ||
            (uri.Scheme != "http" && uri.Scheme != "https") ||
            uri.UserInfo != "" || uri.Query != "" || uri.Fragment != "" ||
            (uri.AbsolutePath != "/" && uri.AbsolutePath.TrimEnd('/') != "/admin"))
            throw new FormatException("请填写展厅电脑的内网地址，例如 192.168.10.20:8765。");
        IPAddress ip;
        if (uri.Scheme == "http" && uri.Host != "localhost")
        {
            if (!IPAddress.TryParse(uri.Host, out ip) || ip.AddressFamily != AddressFamily.InterNetwork)
                throw new FormatException("HTTP 请使用内网 IPv4 地址。");
            byte[] octets = ip.GetAddressBytes();
            if (!(octets[0] == 10 || octets[0] == 127 ||
                (octets[0] == 192 && octets[1] == 168) ||
                (octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31)))
                throw new FormatException("HTTP 请使用内网 IPv4 地址。");
        }
        var builder = new UriBuilder(uri);
        string authority = text.Substring(text.IndexOf("://") + 3).Split('/')[0];
        if (uri.Scheme == "http" && !authority.Contains(":"))
            builder.Port = 8765;
        builder.Path = "/admin";
        return builder.Uri;
    }

    internal static void Check(Uri address)
    {
        var request = (HttpWebRequest)WebRequest.Create(new Uri(address, "/api/setup"));
        request.Timeout = 4500;
        request.ReadWriteTimeout = 4500;
        request.AllowAutoRedirect = false;
        if (address.Scheme == "http") request.Proxy = null;
        using (var response = (HttpWebResponse)request.GetResponse())
        using (var reader = new StreamReader(response.GetResponseStream()))
        {
            string reply = reader.ReadLine() ?? "";
            if (response.StatusCode != HttpStatusCode.OK ||
                (reply != "{\"needed\":false}" && reply != "{\"needed\":true}"))
                throw new InvalidOperationException("该地址没有返回播控服务状态，请检查地址和端口。");
        }
    }

    internal static void OpenPage(Uri address)
    {
        Process.Start(new ProcessStartInfo(address.AbsoluteUri) { UseShellExecute = true });
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length == 2 && args[0] == "--check")
        {
            try { Check(Address(args[1])); return 0; }
            catch (Exception) { return 1; }
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string saved = "";
        string error = "";
        try
        {
            if (File.Exists(AddressFile)) saved = File.ReadAllText(AddressFile).Trim();
            if (saved.Length > 0 && args.Length == 0)
            {
                OpenPage(Address(saved));
                return 0;
            }
        }
        catch (Exception ex) { error = ex.Message; }
        using (var form = new ConnectForm(saved, error))
            Application.Run(form);
        return 0;
    }

    internal sealed class ConnectForm : Form
    {
        readonly TextBox input = new TextBox();
        readonly Button connect = new Button();
        readonly Label status = new Label();

        public ConnectForm(string saved, string error)
        {
            Text = "Smart Display · 展厅主控";
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            Font = new Font("Microsoft YaHei UI", 10);
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(460, 245);
            BackColor = Color.White;
            ForeColor = Color.FromArgb(22, 35, 58);
            var title = new Label { Text = "连接展厅电脑", Font = new Font(Font, FontStyle.Bold),
                Location = new Point(24, 20), AutoSize = true };
            var help = new Label { Text = "输入播放端显示的 LAN 地址，或内网 IP 和端口。",
                Location = new Point(24, 55), AutoSize = true };
            input.SetBounds(24, 91, 410, 33);
            input.Text = saved;
            input.AccessibleName = "展厅电脑地址";
            connect.SetBounds(24, 139, 410, 40);
            connect.Text = "检查连接并打开管理后台";
            connect.BackColor = Color.FromArgb(38, 95, 235);
            connect.ForeColor = Color.White;
            connect.FlatStyle = FlatStyle.Flat;
            connect.FlatAppearance.BorderSize = 0;
            connect.Click += Connect;
            status.SetBounds(24, 188, 410, 50);
            status.Text = error == "" ? "例如 192.168.10.20:8765。登录在浏览器中完成。" : error;
            status.ForeColor = Color.FromArgb(85, 100, 126);
            Controls.AddRange(new Control[] { title, help, input, connect, status });
            AcceptButton = connect;
        }

        async void Connect(object sender, EventArgs e)
        {
            connect.Enabled = input.Enabled = false;
            status.Text = "正在检查本地服务…";
            try
            {
                Uri address = Address(input.Text);
                await Task.Run(() => Check(address));
                File.WriteAllText(AddressFile, address.AbsoluteUri);
                OpenPage(address);
                Close();
            }
            catch (WebException)
            {
                status.Text = "连接失败。请确认服务已启动，核对内网地址和端口。";
            }
            catch (Exception ex) { status.Text = ex.Message; }
            finally
            {
                if (!IsDisposed) connect.Enabled = input.Enabled = true;
            }
        }
    }
}
