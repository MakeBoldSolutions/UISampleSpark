using UISampleSpark.UI.Integrations;
using UISampleSpark.UI.Themes;

namespace UISampleSpark.UI.Extensions;

/// <summary>Registers the shared React demos and their server-owned integrations.</summary>
public static class ReactDemoExtensions
{
    /// <summary>Adds the named, bounded third-party client. Browser headers and cookies are never forwarded.</summary>
    public static IServiceCollection AddReactDemoServices(this IServiceCollection services)
    {
        services.AddMemoryCache();
        services.AddHttpClient<IJokeClient, JokeClient>(client =>
        {
            client.BaseAddress = new Uri("https://v2.jokeapi.dev/");
            client.Timeout = TimeSpan.FromSeconds(8);
            client.MaxResponseContentBufferSize = 64 * 1024;
            client.DefaultRequestHeaders.Accept.ParseAdd("application/json");
            client.DefaultRequestHeaders.UserAgent.ParseAdd("UISampleSpark/1.0");
        }).ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler
        {
            AllowAutoRedirect = false,
            UseCookies = false
        });
        return services;
    }

    /// <summary>Serves separately built documents so the two CSS frameworks stay isolated.</summary>
    public static IEndpointRouteBuilder MapReactDemos(this IEndpointRouteBuilder app)
    {
        app.MapFallbackToFile("/react/bootstrap/{*path:nonfile}", "react/bootstrap/index.html");
        app.MapFallbackToFile("/react/tailwind/{*path:nonfile}", "react/tailwind/index.html");
        // An exact route: the shared app has one page, and a catch-all here would take over the two routes above.
        app.MapMethods("/react", [HttpMethods.Get, HttpMethods.Head], SpkThemeDocument.ServeAsync).ExcludeFromDescription();
        return app;
    }
}
