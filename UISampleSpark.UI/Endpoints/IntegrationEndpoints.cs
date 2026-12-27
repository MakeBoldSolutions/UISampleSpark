using System.Text.Json;
using UISampleSpark.UI.Integrations;

namespace UISampleSpark.UI.Endpoints;

/// <summary>Named same-origin endpoints for third-party integrations; no caller-supplied upstream URLs.</summary>
public static partial class IntegrationEndpoints
{
    /// <summary>Maps the initial integration used by both React showcases.</summary>
    public static IEndpointRouteBuilder MapIntegrationApi(this IEndpointRouteBuilder app)
    {
        app.MapGroup("/api/integrations")
            .WithTags("Integrations")
            .AddEndpointFilter<ApiKeyEndpointFilter>()
            .RequireRateLimiting("PerIpLimit")
            .MapGet("/joke", GetJokeAsync)
            .WithName("GetProgrammingJoke")
            .WithSummary("Get a programming joke through the .NET integration service")
            .WithDescription("Normalizes a safe-mode, single-part programming joke. Successful responses are cached on the server for five minutes.")
            .Produces<JokeDto>()
            .ProducesProblem(StatusCodes.Status502BadGateway)
            .ProducesProblem(StatusCodes.Status504GatewayTimeout)
            .Produces(StatusCodes.Status401Unauthorized)
            .Produces(StatusCodes.Status429TooManyRequests);
        return app;
    }

    private static async Task<IResult> GetJokeAsync(
        IJokeClient client, ILoggerFactory loggerFactory, CancellationToken cancellationToken)
    {
        try
        {
            return Results.Ok(await client.GetAsync(cancellationToken).ConfigureAwait(false));
        }
        catch (OperationCanceledException ex) when (!cancellationToken.IsCancellationRequested)
        {
            LogIntegrationFailure(loggerFactory.CreateLogger("Integrations"), ex);
            return Results.Problem(statusCode: StatusCodes.Status504GatewayTimeout,
                title: "Integration timed out", detail: "The joke provider took too long to respond. Please try again later.");
        }
        catch (Exception ex) when (ex is HttpRequestException or JsonException)
        {
            LogIntegrationFailure(loggerFactory.CreateLogger("Integrations"), ex);
            return Results.Problem(statusCode: StatusCodes.Status502BadGateway,
                title: "Integration unavailable", detail: "The joke provider is unavailable. Please try again later.");
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Programming joke integration failed.")]
    private static partial void LogIntegrationFailure(ILogger logger, Exception exception);
}
