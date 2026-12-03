using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

public sealed class TravelerPrincess : MonoBehaviour
{
    private TcpListener listener;
    private SynchronizationContext main;
    private readonly string token = Guid.NewGuid().ToString("N");
    private volatile bool stopping;
    private string sessionFile;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    public static void StartBridge()
    {
        var host = new GameObject("旅人工具箱 · 梦幻魔法公主");
        DontDestroyOnLoad(host);
        host.AddComponent<TravelerPrincess>();
    }

    private void Awake()
    {
        try
        {
            PrincessValues.TrackGameLoads();
            main = SynchronizationContext.Current;
            Application.runInBackground = true;
            listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            var path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "TravelerWorkshop", "MagicalPrincess");
            Directory.CreateDirectory(path);
            sessionFile = Path.Combine(path, "session.json");
            string info = JsonConvert.SerializeObject(new {
                port = ((IPEndPoint)listener.LocalEndpoint).Port, token,
                root = Directory.GetParent(Application.dataPath).FullName
            });
            string temp = sessionFile + "." + token;
            File.WriteAllText(temp, info, new UTF8Encoding(false));
            if (File.Exists(sessionFile)) File.Replace(temp, sessionFile, null);
            else File.Move(temp, sessionFile);
            new Thread(Serve) { IsBackground = true, Name = "TravelerPrincess" }.Start();
        }
        catch (Exception error)
        {
            Debug.LogError("[TravelerPrincess] " + error);
            if (listener != null) listener.Stop();
        }
    }

    private void Serve()
    {
        while (!stopping)
        {
            try
            {
                using (var client = listener.AcceptTcpClient())
                {
                    client.SendTimeout = client.ReceiveTimeout = 2500;
                    using (var stream = client.GetStream())
                    {
                        var bytes = new byte[1024];
                        int used = 0;
                        while (used < bytes.Length)
                        {
                            int count = stream.Read(bytes, used, bytes.Length - used);
                            if (count == 0) break;
                            used += count;
                            int end = Array.IndexOf(bytes, (byte)10, 0, used);
                            if (end < 0) continue;
                            var req = JObject.Parse(Encoding.UTF8.GetString(bytes, 0, end));
                            if (req["token"]?.Type != JTokenType.String || (string)req["token"] != token) break;
                            byte[] reply = Encoding.UTF8.GetBytes(Dispatch(req) + "\n");
                            stream.Write(reply, 0, reply.Length);
                            break;
                        }
                    }
                }
            }
            catch (SocketException) { if (stopping) return; }
            catch (IOException) { }
            catch (JsonException) { }
            catch (ObjectDisposedException) { return; }
        }
    }

    private string Dispatch(JObject request)
    {
        // Drop a timed-out request if the main thread hasn't picked it up yet.
        object gate = new object();
        bool expired = false;
        string reply = null;
        main.Post(_ =>
        {
            lock (gate)
            {
                if (expired || stopping) return;
                try
                {
                    object data;
                    switch ((string)request["op"])
                    {
                        case "state": data = PrincessValues.State(); break;
                        case "catalog": data = PrincessItems.Catalog(); break;
                        case "set": data = PrincessValues.Set((string)request["key"], (int)request["value"]); break;
                        case "add": data = PrincessItems.Add((string)request["id"], (int)request["quantity"]); break;
                        default: throw new ArgumentException("未知操作。");
                    }
                    reply = JsonConvert.SerializeObject(new { ok = true, data });
                }
                catch (Exception error)
                {
                    reply = JsonConvert.SerializeObject(new { ok = false, message = error.Message });
                }
                Monitor.Pulse(gate);
            }
        }, null);
        lock (gate)
        {
            if (reply == null) Monitor.Wait(gate, 3500);
            expired = reply == null;
            return reply ?? "{\"ok\":false,\"message\":\"游戏正在载入或暂停，请稍后重试。\"}";
        }
    }

    private void OnDestroy()
    {
        stopping = true;
        if (listener != null) listener.Stop();
        try
        {
            if (sessionFile != null && File.Exists(sessionFile) &&
                (string)JObject.Parse(File.ReadAllText(sessionFile))["token"] == token)
                File.Delete(sessionFile);
        }
        catch (IOException) { }
    }
}
