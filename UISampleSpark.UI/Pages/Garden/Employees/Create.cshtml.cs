using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>Adds an employee.</summary>
/// <param name="service">Reads departments and saves the employee.</param>
public class CreateModel(IEmployeeService service) : EmployeeFormPageModel(service)
{
    /// <summary>Shows an empty form.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public Task OnGetAsync(CancellationToken token) => LoadDepartmentsAsync(token);

    /// <summary>Saves a valid form, then shows the new employee.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    /// <returns>A redirect, or the form with its errors.</returns>
    public async Task<IActionResult> OnPostAsync(CancellationToken token)
    {
        await LoadDepartmentsAsync(token);
        if (!IsFormValid())
        {
            return Page();
        }

        EmployeeResponse saved = await Service.SaveAsync(Form.ApplyTo(new EmployeeDto()), token);
        if (saved.Resource is null)
        {
            ModelState.AddModelError(string.Empty, saved.Message);
            return Page();
        }

        Notice = "Employee created.";
        return RedirectToPage("Details", new { id = saved.Resource.Id });
    }
}
