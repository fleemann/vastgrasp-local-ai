// The device window on Windows: a native program of its own. No browser and no web view.
//
// Started by the running client, which hands over its local control address and the access key of
// this launch on standard input. The window only asks that client and shows what it answers; every
// switch is a request to the client, which validates it. Built with the C# compiler that is part of
// Windows (.NET Framework 4.8), see window.ps1.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Documents;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;

[assembly: AssemblyTitle("VastGrasp Lokale KI")]
[assembly: AssemblyProduct("VastGrasp Lokale KI")]
[assembly: AssemblyCompany("VastGrasp")]

public class DeviceWindow : Window
{
    const string Styles = @"
<ResourceDictionary xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml'>
  <SolidColorBrush x:Key='Ink' Color='#14261f'/>
  <SolidColorBrush x:Key='Soft' Color='#5b6f68'/>
  <SolidColorBrush x:Key='Line' Color='#e2e9e5'/>
  <SolidColorBrush x:Key='Brand' Color='#184d40'/>
  <SolidColorBrush x:Key='Tint' Color='#e8f2ee'/>
  <SolidColorBrush x:Key='Page' Color='#f3f6f4'/>
  <SolidColorBrush x:Key='Warn' Color='#9a5b00'/>
  <SolidColorBrush x:Key='WarnTint' Color='#fdf1dc'/>
  <Style x:Key='Switch' TargetType='CheckBox'>
    <Setter Property='Cursor' Value='Hand'/>
    <Setter Property='VerticalAlignment' Value='Center'/>
    <Setter Property='FocusVisualStyle' Value='{x:Null}'/>
    <Setter Property='Template'>
      <Setter.Value>
        <ControlTemplate TargetType='CheckBox'>
          <Grid Width='46' Height='26' Background='Transparent'>
            <Border x:Name='Track' CornerRadius='13' Background='#c3cec9'/>
            <Border x:Name='Ring' CornerRadius='15' Margin='-3' BorderThickness='2' BorderBrush='Transparent'/>
            <Ellipse x:Name='Knob' Width='20' Height='20' Fill='White' HorizontalAlignment='Left' Margin='3,0,0,0'>
              <Ellipse.Effect><DropShadowEffect BlurRadius='4' ShadowDepth='1' Opacity='0.25'/></Ellipse.Effect>
              <Ellipse.RenderTransform><TranslateTransform x:Name='Slide' X='0'/></Ellipse.RenderTransform>
            </Ellipse>
          </Grid>
          <ControlTemplate.Triggers>
            <Trigger Property='IsChecked' Value='True'>
              <Setter TargetName='Track' Property='Background' Value='#184d40'/>
              <Trigger.EnterActions><BeginStoryboard><Storyboard>
                <DoubleAnimation Storyboard.TargetName='Slide' Storyboard.TargetProperty='X' To='20' Duration='0:0:0.12'/>
              </Storyboard></BeginStoryboard></Trigger.EnterActions>
              <Trigger.ExitActions><BeginStoryboard><Storyboard>
                <DoubleAnimation Storyboard.TargetName='Slide' Storyboard.TargetProperty='X' To='0' Duration='0:0:0.12'/>
              </Storyboard></BeginStoryboard></Trigger.ExitActions>
            </Trigger>
            <Trigger Property='IsKeyboardFocused' Value='True'><Setter TargetName='Ring' Property='BorderBrush' Value='#184d40'/></Trigger>
            <Trigger Property='IsEnabled' Value='False'><Setter Property='Opacity' Value='0.4'/></Trigger>
          </ControlTemplate.Triggers>
        </ControlTemplate>
      </Setter.Value>
    </Setter>
  </Style>
  <Style x:Key='Plain' TargetType='Button'>
    <Setter Property='Foreground' Value='#14261f'/>
    <Setter Property='Background' Value='White'/>
    <Setter Property='BorderBrush' Value='#c5d1cc'/>
    <Setter Property='FontWeight' Value='SemiBold'/>
    <Setter Property='Padding' Value='18,8'/>
    <Setter Property='Cursor' Value='Hand'/>
    <Setter Property='Margin' Value='0,0,8,0'/>
    <Setter Property='Template'>
      <Setter.Value>
        <ControlTemplate TargetType='Button'>
          <Border x:Name='Box' CornerRadius='9' Background='{TemplateBinding Background}' BorderBrush='{TemplateBinding BorderBrush}' BorderThickness='1' Padding='{TemplateBinding Padding}'>
            <ContentPresenter HorizontalAlignment='Center' VerticalAlignment='Center'/>
          </Border>
          <ControlTemplate.Triggers>
            <Trigger Property='IsMouseOver' Value='True'><Setter TargetName='Box' Property='Opacity' Value='0.86'/></Trigger>
            <Trigger Property='IsKeyboardFocused' Value='True'><Setter TargetName='Box' Property='BorderBrush' Value='#184d40'/><Setter TargetName='Box' Property='BorderThickness' Value='2'/></Trigger>
            <Trigger Property='IsEnabled' Value='False'><Setter Property='Opacity' Value='0.45'/></Trigger>
          </ControlTemplate.Triggers>
        </ControlTemplate>
      </Setter.Value>
    </Setter>
  </Style>
  <Style x:Key='Main' TargetType='Button' BasedOn='{StaticResource Plain}'>
    <Setter Property='Foreground' Value='White'/>
    <Setter Property='Background' Value='#184d40'/>
    <Setter Property='BorderBrush' Value='#184d40'/>
  </Style>
  <Style x:Key='Fold' TargetType='Expander'>
    <Setter Property='Foreground' Value='#5b6f68'/>
    <Setter Property='FontWeight' Value='SemiBold'/>
    <Setter Property='Margin' Value='0,4,0,10'/>
  </Style>
</ResourceDictionary>";

    readonly string origin, key;
    readonly ResourceDictionary look;
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Dictionary<string, object> words = new Dictionary<string, object>();
    readonly Dictionary<string, bool> open = new Dictionary<string, bool>();
    readonly DispatcherTimer timer = new DispatcherTimer();
    int turn;
    bool busy, filling;
    string drawn = "";

    TextBlock pillText, link, status, setup, note, news, title, subtitle;
    Border pill, banner, ask;
    Ellipse pillDot;
    Button retry, forget, stop, sure, keep, seen;
    CheckBox pause, autostart;
    StackPanel groups;
    FrameworkElement autoRow;
    readonly List<TextBlock> fixedTexts = new List<TextBlock>();
    readonly List<KeyValuePair<ContentControl, string>> fixedButtons = new List<KeyValuePair<ContentControl, string>>();

    Brush B(string name) { return (Brush)look[name]; }

    string T(string german)
    {
        object english;
        return words.TryGetValue(german, out english) && english is string ? (string)english : german;
    }

    public DeviceWindow(string origin, string key)
    {
        this.origin = origin;
        this.key = key;
        look = (ResourceDictionary)XamlReader.Parse(Styles);
        Title = "VastGrasp · Lokale KI";
        Width = 600;
        Height = 900;
        MinWidth = 440;
        MinHeight = 420;
        Background = B("Page");
        Foreground = B("Ink");
        FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI");
        FontSize = 14.5;
        UseLayoutRounding = true;
        TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        try
        {
            IntPtr icon = ExtractIcon(IntPtr.Zero, Assembly.GetExecutingAssembly().Location, 0);
            if (icon != IntPtr.Zero)
                Icon = Imaging.CreateBitmapSourceFromHIcon(icon, Int32Rect.Empty, BitmapSizeOptions.FromEmptyOptions());
        }
        catch (Exception) { }
        Content = Build();
        timer.Interval = TimeSpan.FromSeconds(1.5);
        timer.Tick += delegate { Ask("status", null); };
        Loaded += delegate { Ask("words", null); };
    }

    // ---------------------------------------------------------------- layout

    TextBlock Text(string text, double size, FontWeight weight, Brush brush)
    {
        TextBlock block = new TextBlock();
        block.Text = text;
        block.FontSize = size;
        block.FontWeight = weight;
        block.Foreground = brush;
        block.TextWrapping = TextWrapping.Wrap;
        return block;
    }

    TextBlock Fixed(string german, double size, FontWeight weight, Brush brush)
    {
        TextBlock block = Text(german, size, weight, brush);
        block.Tag = german;
        fixedTexts.Add(block);
        return block;
    }

    TextBlock Heading(string german)
    {
        TextBlock block = Fixed(german, 11.5, FontWeights.SemiBold, B("Soft"));
        block.Tag = german;
        block.Text = german.ToUpperInvariant();
        block.Margin = new Thickness(0, 0, 0, 4);
        return block;
    }

    Button Push(string german, string style)
    {
        Button button = new Button();
        button.Content = german;
        button.Style = (Style)look[style];
        fixedButtons.Add(new KeyValuePair<ContentControl, string>(button, german));
        return button;
    }

    Border Card(UIElement child)
    {
        Border card = new Border();
        card.Background = Brushes.White;
        card.BorderBrush = B("Line");
        card.BorderThickness = new Thickness(1);
        card.CornerRadius = new CornerRadius(16);
        card.Padding = new Thickness(22, 18, 22, 18);
        card.Margin = new Thickness(0, 0, 0, 14);
        card.Child = child;
        return card;
    }

    CheckBox Switch()
    {
        CheckBox box = new CheckBox();
        box.Style = (Style)look["Switch"];
        return box;
    }

    // One line: title with tags, a description, and an optional control at the right.
    Grid Row(string title, string text, UIElement control, IList<string[]> tags, out StackPanel body)
    {
        Grid row = new Grid();
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        body = new StackPanel();
        WrapPanel head = new WrapPanel();
        TextBlock name = Text(title, 15.5, FontWeights.SemiBold, B("Ink"));
        name.Margin = new Thickness(0, 0, 8, 0);
        head.Children.Add(name);
        if (tags != null)
            foreach (string[] tag in tags)
                head.Children.Add(Chip(tag[1], tag[0]));
        body.Children.Add(head);
        if (!string.IsNullOrEmpty(text))
        {
            TextBlock about = Text(text, 13.5, FontWeights.Normal, B("Soft"));
            about.Margin = new Thickness(0, 2, 0, 0);
            body.Children.Add(about);
        }
        row.Children.Add(body);
        if (control != null)
        {
            FrameworkElement element = (FrameworkElement)control;
            element.Margin = new Thickness(16, 0, 0, 0);
            element.VerticalAlignment = VerticalAlignment.Center;
            Grid.SetColumn(element, 1);
            row.Children.Add(element);
        }
        return row;
    }

    Border Chip(string text, string kind)
    {
        Border tag = new Border();
        tag.CornerRadius = new CornerRadius(9);
        tag.Padding = new Thickness(8, 1, 8, 2);
        tag.Margin = new Thickness(0, 2, 6, 0);
        tag.VerticalAlignment = VerticalAlignment.Center;
        Brush ink = Brushes.White;
        if (kind == "new") tag.Background = B("Brand");
        else if (kind == "ok") { tag.Background = B("Tint"); ink = B("Brand"); }
        else if (kind == "kind") { tag.Background = Brushes.Transparent; ink = B("Soft"); tag.Padding = new Thickness(0, 1, 0, 2); }
        else { tag.Background = B("WarnTint"); ink = B("Warn"); }
        tag.Child = Text(kind == "kind" ? text.ToUpperInvariant() : text, 11.5, FontWeights.SemiBold, ink);
        return tag;
    }

    Border Divider()
    {
        Border line = new Border();
        line.Height = 1;
        line.Background = B("Line");
        line.Margin = new Thickness(0, 12, 0, 12);
        return line;
    }

    UIElement Build()
    {
        StackPanel page = new StackPanel();
        page.MaxWidth = 620;
        page.Margin = new Thickness(18, 18, 18, 24);

        // Header: mark, name, state
        Grid header = new Grid();
        header.Margin = new Thickness(6, 2, 6, 16);
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        Border mark = new Border();
        mark.Width = 38;
        mark.Height = 38;
        mark.CornerRadius = new CornerRadius(11);
        mark.Background = B("Brand");
        System.Windows.Shapes.Path check = new System.Windows.Shapes.Path();
        check.Data = Geometry.Parse("M 10,13 L 19,26 L 28,13");
        check.Stroke = Brushes.White;
        check.StrokeThickness = 3.6;
        check.StrokeStartLineCap = PenLineCap.Round;
        check.StrokeEndLineCap = PenLineCap.Round;
        check.StrokeLineJoin = PenLineJoin.Round;
        mark.Child = check;
        header.Children.Add(mark);
        StackPanel names = new StackPanel();
        names.Margin = new Thickness(12, 0, 0, 0);
        names.VerticalAlignment = VerticalAlignment.Center;
        title = Text("VastGrasp", 18, FontWeights.SemiBold, B("Ink"));
        subtitle = Fixed("Lokale KI auf diesem Rechner", 12.5, FontWeights.Normal, B("Soft"));
        names.Children.Add(title);
        names.Children.Add(subtitle);
        Grid.SetColumn(names, 1);
        header.Children.Add(names);
        pill = new Border();
        pill.CornerRadius = new CornerRadius(14);
        pill.Padding = new Thickness(12, 5, 14, 6);
        pill.VerticalAlignment = VerticalAlignment.Center;
        StackPanel pillBody = new StackPanel();
        pillBody.Orientation = Orientation.Horizontal;
        pillDot = new Ellipse();
        pillDot.Width = 8;
        pillDot.Height = 8;
        pillDot.Margin = new Thickness(0, 1, 7, 0);
        pillText = Text("Startet", 13, FontWeights.SemiBold, B("Soft"));
        pillBody.Children.Add(pillDot);
        pillBody.Children.Add(pillText);
        pill.Child = pillBody;
        Grid.SetColumn(pill, 2);
        header.Children.Add(pill);
        Pill("Startet", "");
        page.Children.Add(header);

        // Connection
        StackPanel connection = new StackPanel();
        connection.Children.Add(Heading("Verbindung"));
        link = Text("Verbindung wird geprüft", 20, FontWeights.SemiBold, B("Ink"));
        status = Text("Geräteclient startet.", 14, FontWeights.Normal, B("Soft"));
        status.Margin = new Thickness(0, 2, 0, 0);
        connection.Children.Add(link);
        connection.Children.Add(status);
        StackPanel actions = new StackPanel();
        actions.Orientation = Orientation.Horizontal;
        actions.Margin = new Thickness(0, 14, 0, 0);
        retry = Push("Verbinden", "Main");
        forget = Push("Trennen", "Plain");
        retry.Visibility = Visibility.Collapsed;
        forget.Visibility = Visibility.Collapsed;
        retry.Click += delegate { Ask("retry", null); };
        forget.Click += delegate { ask.Visibility = Visibility.Visible; };
        actions.Children.Add(retry);
        actions.Children.Add(forget);
        connection.Children.Add(actions);
        StackPanel question = new StackPanel();
        question.Children.Add(Fixed("Dieses Gerät trennen? Der Geräteschlüssel wird auf der Plattform widerrufen und von diesem Rechner gelöscht.",
                                    14, FontWeights.Normal, B("Ink")));
        StackPanel answers = new StackPanel();
        answers.Orientation = Orientation.Horizontal;
        answers.Margin = new Thickness(0, 12, 0, 0);
        sure = Push("Gerät trennen", "Main");
        keep = Push("Abbrechen", "Plain");
        sure.Click += delegate { ask.Visibility = Visibility.Collapsed; Ask("forget", null); };
        keep.Click += delegate { ask.Visibility = Visibility.Collapsed; };
        answers.Children.Add(sure);
        answers.Children.Add(keep);
        question.Children.Add(answers);
        ask = new Border();
        ask.Background = B("WarnTint");
        ask.CornerRadius = new CornerRadius(12);
        ask.Padding = new Thickness(16, 14, 16, 14);
        ask.Margin = new Thickness(0, 14, 0, 0);
        ask.Visibility = Visibility.Collapsed;
        ask.Child = question;
        connection.Children.Add(ask);
        page.Children.Add(Card(connection));

        // News
        Grid fresh = new Grid();
        fresh.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        fresh.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        StackPanel freshText = new StackPanel();
        freshText.Children.Add(Fixed("Neu im Katalog", 15.5, FontWeights.SemiBold, B("Ink")));
        news = Text("", 13.5, FontWeights.Normal, B("Soft"));
        freshText.Children.Add(news);
        fresh.Children.Add(freshText);
        seen = Push("Gesehen", "Plain");
        seen.Margin = new Thickness(12, 0, 0, 0);
        seen.VerticalAlignment = VerticalAlignment.Center;
        seen.Click += delegate { Ask("seen", null); };
        Grid.SetColumn(seen, 1);
        fresh.Children.Add(seen);
        banner = Card(fresh);
        banner.Background = B("Tint");
        banner.BorderBrush = B("Brand");
        banner.Visibility = Visibility.Collapsed;
        page.Children.Add(banner);

        // Permissions
        StackPanel permissions = new StackPanel();
        permissions.Children.Add(Heading("Freigaben"));
        permissions.Children.Add(Fixed("Lege fest, was dieser Rechner für Aufträge verwenden darf. Eine Änderung gilt sofort.",
                                       14, FontWeights.Normal, B("Soft")));
        groups = new StackPanel();
        groups.Margin = new Thickness(0, 12, 0, 0);
        permissions.Children.Add(groups);
        setup = Text("Hardware wird geprüft.", 13.5, FontWeights.Normal, B("Soft"));
        setup.Margin = new Thickness(0, 6, 0, 0);
        permissions.Children.Add(setup);
        page.Children.Add(Card(permissions));

        // Operation
        StackPanel operation = new StackPanel();
        operation.Children.Add(Heading("Betrieb"));
        StackPanel unused;
        pause = Switch();
        pause.IsEnabled = false;
        pause.Click += delegate { if (!filling) Ask("pause", null); };
        Grid pauseRow = Row("Aufträge annehmen", "Ausgeschaltet pausiert der Rechner, bleibt aber verbunden.", pause, null, out unused);
        Translate(pauseRow);
        pauseRow.Margin = new Thickness(0, 8, 0, 0);
        operation.Children.Add(pauseRow);
        StackPanel autoPanel = new StackPanel();
        autoPanel.Children.Add(Divider());
        autostart = Switch();
        autostart.Click += delegate { if (!filling) Ask("autostart", null); };
        Grid startRow = Row("Mit Windows starten", "Der Client arbeitet nach der Anmeldung im Hintergrund.", autostart, null, out unused);
        Translate(startRow);
        autoPanel.Children.Add(startRow);
        autoRow = autoPanel;
        operation.Children.Add(autoPanel);
        operation.Children.Add(Divider());
        stop = Push("Beenden", "Plain");
        stop.Margin = new Thickness(0);
        stop.Click += delegate { Ask("stop", null); };
        Grid stopRow = Row("Client beenden", "Stoppt alle Aufträge bis zum nächsten Start.", stop, null, out unused);
        Translate(stopRow);
        operation.Children.Add(stopRow);
        page.Children.Add(Card(operation));

        note = Text("", 12.5, FontWeights.Normal, B("Soft"));
        note.Margin = new Thickness(8, 2, 8, 0);
        page.Children.Add(note);

        ScrollViewer scroll = new ScrollViewer();
        scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
        scroll.HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled;
        scroll.Content = page;
        return scroll;
    }

    // Texts of a fixed row are looked up by their German wording once the word table has arrived.
    void Translate(Panel panel)
    {
        foreach (object child in panel.Children)
        {
            TextBlock block = child as TextBlock;
            Panel inner = child as Panel;
            if (block != null) { block.Tag = block.Text; fixedTexts.Add(block); }
            else if (inner != null) Translate(inner);
        }
    }

    void ApplyWords()
    {
        foreach (TextBlock block in fixedTexts)
        {
            string german = (string)block.Tag;
            block.Text = block.FontSize < 12 ? T(german).ToUpperInvariant() : T(german);
        }
        foreach (KeyValuePair<ContentControl, string> button in fixedButtons)
            button.Key.Content = T(button.Value);
        Title = T("VastGrasp · Lokale KI");
    }

    void Pill(string german, string kind)
    {
        pillText.Text = T(german);
        Brush ink = kind == "good" ? B("Brand") : kind == "wait" ? B("Warn") : B("Soft");
        pill.Background = kind == "good" ? B("Tint") : kind == "wait" ? B("WarnTint") : new SolidColorBrush(Color.FromRgb(0xe6, 0xeb, 0xe9));
        pillText.Foreground = ink;
        pillDot.Fill = ink;
    }

    // ---------------------------------------------------------------- client

    void Ask(string action, Dictionary<string, object> extra)
    {
        if (action == "status" && busy) return;
        Dictionary<string, object> body = extra ?? new Dictionary<string, object>();
        body["action"] = action == "words" ? "status" : action;
        string payload = json.Serialize(body);
        int mine = ++turn;
        busy = true;
        timer.Stop();
        ThreadPool.QueueUserWorkItem(delegate
        {
            Dictionary<string, object> answer = null, table = null;
            try
            {
                if (action == "words") table = Send(json.Serialize(new Dictionary<string, object> { { "action", "words" } }));
                answer = Send(payload);
            }
            catch (Exception) { }
            Dispatcher.BeginInvoke(new Action(delegate
            {
                busy = false;
                if (table != null)
                {
                    foreach (KeyValuePair<string, object> word in table) words[word.Key] = word.Value;
                    ApplyWords();
                }
                if (answer == null) { Gone(); return; }
                if (mine != turn) { timer.Start(); return; }  // A newer request is on its way.
                Show(answer);
                if (!Flag(answer, "stopped")) timer.Start();
            }));
        });
    }

    Dictionary<string, object> Send(string payload)
    {
        HttpWebRequest request = (HttpWebRequest)WebRequest.Create(origin + "/control");
        request.Method = "POST";
        request.Proxy = null;  // The client is on this computer. No proxy ever sees the key.
        request.AllowAutoRedirect = false;
        request.Timeout = 6000;
        request.ContentType = "application/json";
        request.Headers["Authorization"] = "Bearer " + key;
        request.Headers["Origin"] = origin;
        byte[] data = Encoding.UTF8.GetBytes(payload);
        request.ContentLength = data.Length;
        using (Stream stream = request.GetRequestStream()) stream.Write(data, 0, data.Length);
        using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
        using (StreamReader reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
            return json.Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
    }

    static bool Flag(IDictionary<string, object> data, string name)
    {
        object value;
        return data.TryGetValue(name, out value) && value is bool && (bool)value;
    }

    static string Str(IDictionary<string, object> data, string name)
    {
        object value;
        return data.TryGetValue(name, out value) && value != null ? value.ToString() : "";
    }

    static IEnumerable<Dictionary<string, object>> List(IDictionary<string, object> data, string name)
    {
        object value;
        if (data.TryGetValue(name, out value) && value is IEnumerable && !(value is string))
            foreach (object entry in (IEnumerable)value)
                if (entry is Dictionary<string, object>) yield return (Dictionary<string, object>)entry;
    }

    static List<string> Strings(IDictionary<string, object> data, string name)
    {
        List<string> result = new List<string>();
        object value;
        if (data.TryGetValue(name, out value) && value is IEnumerable && !(value is string))
            foreach (object entry in (IEnumerable)value)
                if (entry != null) result.Add(entry.ToString());
        return result;
    }

    void Gone()
    {
        status.Text = T("Der Client läuft nicht mehr. Öffne VastGrasp Lokale KI erneut.");
        Pill("Beendet", "");
        pause.IsEnabled = false;
        stop.IsEnabled = false;
    }

    void Show(Dictionary<string, object> data)
    {
        filling = true;
        bool stopped = Flag(data, "stopped"), paused = Flag(data, "paused"), connected = Flag(data, "connected");
        bool paired = Flag(data, "paired"), revoking = Flag(data, "revoking");
        Pill(stopped ? "Beendet" : paused ? "Pausiert" : connected ? "Verbunden" : paired ? "Gekoppelt" : "Nicht verbunden",
             stopped ? "" : paused || paired && !connected ? "wait" : connected ? "good" : "");
        link.Text = Str(data, "link");
        status.Text = Str(data, "status");
        setup.Text = Str(data, "setup");
        note.Text = Str(data, "note");
        retry.Visibility = Flag(data, "retry") ? Visibility.Visible : Visibility.Collapsed;
        retry.Content = T(revoking ? "Widerruf wiederholen" : "Verbinden");
        forget.Visibility = paired && !revoking ? Visibility.Visible : Visibility.Collapsed;
        if (forget.Visibility != Visibility.Visible) ask.Visibility = Visibility.Collapsed;
        pause.IsChecked = !paused;
        pause.IsEnabled = !stopped && (Flag(data, "running") || paused);
        stop.IsEnabled = !stopped;
        object auto;
        data.TryGetValue("autostart", out auto);
        autoRow.Visibility = auto is bool ? Visibility.Visible : Visibility.Collapsed;
        autostart.IsChecked = auto is bool && (bool)auto;
        List<string> titles = Strings(data, "news");
        banner.Visibility = titles.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        news.Text = string.Join(", ", titles.ToArray());
        object list;
        data.TryGetValue("groups", out list);
        string now = json.Serialize(list);
        if (now != drawn)
        {
            drawn = now;
            Groups(data);
        }
        filling = false;
    }

    void Groups(Dictionary<string, object> data)
    {
        groups.Children.Clear();
        bool first = true;
        foreach (Dictionary<string, object> group in List(data, "groups"))
        {
            string id = Str(group, "id");
            bool on = Flag(group, "on");
            if (!first) groups.Children.Add(Divider());
            first = false;
            CheckBox all = null;
            if (Flag(group, "switch"))
            {
                all = Switch();
                all.IsChecked = on;
                all.Click += delegate(object sender, RoutedEventArgs e)
                {
                    Ask("allow", new Dictionary<string, object> { { "name", id }, { "on", ((CheckBox)sender).IsChecked == true } });
                };
            }
            List<string[]> kinds = new List<string[]>();
            if (id == "ollama") kinds.Add(new[] { "kind", "Ollama" });
            if (id == "comfy") kinds.Add(new[] { "kind", "ComfyUI" });
            StackPanel body;
            groups.Children.Add(Row(Str(group, "label"), Str(group, "note"), all, kinds, out body));

            StackPanel items = null;
            foreach (Dictionary<string, object> item in List(group, "items"))
            {
                if (items == null) items = new StackPanel();
                else items.Children.Add(Divider());
                string item_id = Str(item, "id"), state = Str(item, "state");
                List<string[]> tags = new List<string[]>();
                if (Flag(item, "fresh")) tags.Add(new[] { "new", T("Neu") });
                if (state == "ready") tags.Add(new[] { "ok", T("Installiert") });
                if (state == "loading") tags.Add(new[] { "todo", T("Wird eingerichtet") });
                if (state == "soon") tags.Add(new[] { "todo", T("Folgt") });
                if (Flag(item, "slow") && state != "soon") tags.Add(new[] { "todo", T("Wenig Grafikspeicher") });
                if (Flag(item, "cpu")) tags.Add(new[] { "todo", T("Auf dem Prozessor") });
                CheckBox one = null;
                if (state != "soon")
                {
                    one = Switch();
                    one.IsChecked = Flag(item, "on");
                    one.IsEnabled = on;
                    one.Click += delegate(object sender, RoutedEventArgs e)
                    {
                        Ask("item", new Dictionary<string, object> { { "id", item_id }, { "on", ((CheckBox)sender).IsChecked == true } });
                    };
                }
                items.Children.Add(Entry(item, one, tags, null));
            }
            if (items != null)
            {
                Border box = new Border();
                box.Background = B("Page");
                box.CornerRadius = new CornerRadius(12);
                box.Padding = new Thickness(16, 12, 16, 12);
                box.Margin = new Thickness(0, 10, 0, 4);
                box.Opacity = on ? 1 : 0.5;
                box.Child = items;
                groups.Children.Add(box);
            }

            StackPanel more = null;
            int count = 0;
            foreach (Dictionary<string, object> item in List(group, "more"))
            {
                if (more == null) more = new StackPanel();
                else more.Children.Add(Divider());
                count++;
                List<string[]> tags = new List<string[]>();
                if (Flag(item, "fresh")) tags.Add(new[] { "new", T("Neu") });
                more.Children.Add(Entry(item, null, tags, Str(item, "need")));
            }
            if (more != null)
            {
                Border box = new Border();
                box.BorderBrush = new SolidColorBrush(Color.FromRgb(0xcf, 0xd9, 0xd4));
                box.BorderThickness = new Thickness(1);
                box.CornerRadius = new CornerRadius(12);
                box.Padding = new Thickness(16, 12, 16, 12);
                box.Margin = new Thickness(0, 8, 0, 0);
                box.Child = more;
                Expander fold = new Expander();
                fold.Style = (Style)look["Fold"];
                fold.Header = T("Nicht für diesen Rechner") + " (" + count + ")";
                fold.Content = box;
                bool wanted;
                fold.IsExpanded = open.TryGetValue(id, out wanted) ? wanted : items == null;
                fold.Expanded += delegate { open[id] = true; };
                fold.Collapsed += delegate { open[id] = false; };
                fold.Margin = new Thickness(0, 10, 0, 0);
                groups.Children.Add(fold);
            }
        }
    }

    UIElement Entry(Dictionary<string, object> item, UIElement control, IList<string[]> tags, string need)
    {
        string text = Str(item, "text"), size = Str(item, "size");
        if (size != "") text = text == "" ? size : text + " · " + size;
        StackPanel body;
        Grid row = Row(Str(item, "title"), text, control, tags, out body);
        List<string> parts = Strings(item, "parts");
        if (parts.Count > 0)
        {
            TextBlock files = Text(T("Dateien") + ": " + string.Join(", ", parts.ToArray()), 12, FontWeights.Normal, B("Soft"));
            files.Margin = new Thickness(0, 5, 0, 0);
            body.Children.Add(files);
        }
        if (!string.IsNullOrEmpty(need))
        {
            TextBlock why = Text(need, 13, FontWeights.SemiBold, B("Warn"));
            why.Margin = new Thickness(0, 5, 0, 0);
            body.Children.Add(why);
        }
        return row;
    }

    // ---------------------------------------------------------------- start

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr ExtractIcon(IntPtr instance, string file, int index);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr FindWindow(string kind, string title);

    [DllImport("user32.dll")]
    static extern bool SetForegroundWindow(IntPtr window);

    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int command);

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    [STAThread]
    public static int Main()
    {
        // The address and the key of this launch arrive on standard input: "http://127.0.0.1:PORT KEY".
        string line = Console.In.ReadLine() ?? "";
        string[] parts = line.Trim().Split(' ');
        Uri address;
        if (parts.Length != 2 || !Uri.TryCreate(parts[0], UriKind.Absolute, out address) || address.Scheme != "http"
            || address.Host != "127.0.0.1" || parts[0] != "http://127.0.0.1:" + address.Port || parts[1].Length < 20)
            return 2;
        bool created;
        using (Mutex single = new Mutex(true, "Local\\VastGraspDeviceWindow", out created))
        {
            if (!created)
            {
                foreach (string name in new[] { "VastGrasp · Lokale KI", "VastGrasp · Local AI" })
                {
                    IntPtr other = FindWindow(null, name);
                    if (other != IntPtr.Zero) { ShowWindow(other, 9); SetForegroundWindow(other); }
                }
                return 0;
            }
            SetCurrentProcessExplicitAppUserModelID("VastGrasp.LocalAI");
            Application app = new Application();
            app.ShutdownMode = ShutdownMode.OnMainWindowClose;
            return app.Run(new DeviceWindow(parts[0], parts[1]));
        }
    }
}
