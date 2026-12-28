using UISampleSpark.Core.Interfaces;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>Confirms and deletes an employee. The dialog on other pages posts here too.</summary>
/// <param name="service">Reads and deletes employees.</param>
public class DeleteModel(IEmployeeService service) : EmployeePageModel(service)
{
    /// <summary>Asks the visitor to confirm.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public Task OnGetAsync(int id, CancellationToken token) => LoadAsync(id, token);

    /// <summary>Deletes the employee, then shows the list.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    /// <returns>A redirect, or a 404 page when another visitor deleted the employee first.</returns>
    public async Task<IActionResult> OnPostAsync(int id, CancellationToken token)
    {
        if (!await LoadAsync(id, token) || !(await Service.DeleteAsync(id, token)).Success)
        {
            Response.StatusCode = StatusCodes.Status404NotFound;
            return Page();
        }

        Notice = "Employee deleted.";
        return RedirectToPage("Index");
    }
}
